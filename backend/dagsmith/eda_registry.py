"""Electronics tools: facts read from their makers' pages, a state worked out from what was seen on this computer, and fixed rules to choose one.

"Not confirmed" means that no page that was read says it. No state is typed in anywhere.
"""
import ctypes
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.exc import DatabaseError
from sqlalchemy.orm import Session

from . import db as tables
from . import eda, spice
from .db import Artifact, ToolCheck, session
from .spice_examples import EXAMPLES

router = APIRouter()

STATES = ["Not installed", "Detected", "Version verified", "Integration configured", "Diagnostic passed", "Sample simulation passed", "Automated workflow verified",
          "Production-ready for the documented scope"]
CHECKED_ON = "2026-12-29"
NC = "Not confirmed"
OP, DC, TRAN, AC, NOISE, SP = "Operating point", "DC sweep", "Transient", "AC (frequency)", "Noise", "S-parameter"
WORDS = {"op": OP, "dc": DC, "tran": TRAN, "ac": AC, "noise": NOISE}
TOY = "For learning and quick tries. It is not a professional validation tool"
NO_CLI = "None is described on the pages that were read"
OSD = ("https://opensource.org/osd", "Commercial use: an open source license may not forbid use in a business")
ADI = "https://analogdevicesinc.github.io/ltspice-reference/"
LABCENTER = "https://www.labcenter.com/"
SIMETRIX = "https://www.simetrix.co.uk/"
SIMPLIS = "https://www.simplistechnologies.com/documentation/simplis/"
SPECTRUM = "http://www.spectrum-soft.com/"
SIMULIDE = "https://simulide.com/p/"
TINKERCAD = "https://www.tinkercad.com/help-center/"
BLUEGRAYS = "https://bluegrays.com/en/blog/tinkercad-arduino-simulator-tutorial"


def _tool(id: str, name: str, vendor: str, group: str, priority: int, scope: str, sources: list[tuple[str, str]], **facts) -> dict:
    empty = {"license": NC, "commercial_use": NC, "os": [NC], "formats_in": [NC], "formats_out": [NC], "dialects": [NC], "analyses": [NC], "models": NC, "netlist": NC, "automation": NC,
             "cli": NO_CLI, "gui_automation": "Dagsmith does not drive its window", "result_formats": [NC], "limitations": [], "install": ""}
    if group == "interactive":
        facts["limitations"] = [TOY, *facts.get("limitations", [])]
    return {"id": id, "name": name, "vendor": vendor, "group": group, "priority": priority, "scope": scope, **empty, **facts, "sources": [{"url": u, "what": w} for u, w in sources], "checked_on": CHECKED_ON}


TOOLS = [
    _tool("kicad", "KiCad", "KiCad project", "eda", 1, "Schematics, rule checks, board layout and factory files", [
        ("https://www.kicad.org/about/licenses/", "License: GPL version 3 or later for the program, CC-BY-SA 4.0 for its libraries"),
        ("https://www.kicad.org/libraries/license/", "Commercial use: the libraries may be used in commercial and closed designs, and your design keeps its own license"), OSD,
        ("https://docs.kicad.org/10.0/en/cli/cli.html", "Automation: every kicad-cli command and its formats. None of them runs a simulation"),
        ("https://docs.kicad.org/10.0/en/eeschema/eeschema.html", "Simulation with ngspice, the analyses in the window, and which schematics it imports"),
        ("https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html", "Board layout, design rules and factory files"),
        ("https://www.kicad.org/help/system-requirements/", "Systems: Windows 10 and Server, macOS 13 to 15, some Linux versions. Windows 11 is marked TBD")],
        license="GPL version 3 or later. Libraries: CC-BY-SA 4.0 with an exception for designs", commercial_use="Allowed", os=["Windows 10", "Windows 11 (listed as TBD)", "macOS 13 to 15", "Linux"],
        formats_in=["KiCad schematic (.kicad_sch)", "KiCad board (.kicad_pcb)", "Altium schematic (.SchDoc)", "Eagle schematic (.sch)", "LTspice schematic (.asc)", "PADS Logic (.asc, .txt)", "CADSTAR (.csa)", "EasyEDA (.json, .epro)", "Boards from Altium, Eagle, CADSTAR, PADS, P-CAD and Fabmaster"],
        formats_out=["Gerber", "Drill files", "ODB++", "IPC-2581", "IPC-D-356", "STEP", "PDF", "SVG", "DXF", "Parts list (CSV)", "Netlists: KiCad, SPICE, CADSTAR, OrCAD PCB2, PADS, Allegro"],
        dialects=["Those of ngspice"], analyses=[OP, DC, AC, TRAN, "Pole-zero", NOISE, SP, "FFT"], models="SPICE models that ngspice reads", netlist="Writes a SPICE netlist from a schematic",
        automation="Dagsmith writes a schematic and runs KiCad's electrical rule check on it", cli="kicad-cli: rule checks (sch erc, pcb drc), exports, board import and job sets. It has no command to simulate", result_formats=["Rule check report (JSON or text)"],
        limitations=["Dagsmith makes a board only for its own circuits, with a simple router of its own, because KiCad has no autorouter", "Simulation in KiCad works only in its window, and the engine is ngspice", "An imported LTspice schematic can lose its simulation commands"],
        install="winget install KiCad.KiCad"),
    _tool("ngspice", "ngspice", "ngspice project", "spice", 1, "Analog circuits, and digital parts by events, from a netlist", [
        ("https://ngspice.sourceforge.io/devel.html", "License: modified BSD, with few exceptions"), OSD,
        ("https://ngspice.sourceforge.io/docs/ngspice-html-manual/manual.xhtml", "Automation: batch mode (-b) and raw files, chapter 12. Analyses, chapter 11. Compatibility modes, chapter 12.11"),
        ("https://ngspice.sourceforge.io/shared.html", "Automation: a shared library that another program loads and controls"),
        ("https://ngspice.sourceforge.io/index.html", "Digital parts by events, and models made for PSpice, LTspice and HSPICE"),
        ("https://ngspice.sourceforge.io/download.html", "Systems: version 47 is a 64-bit program for Windows 10 or later. Linux and macOS get it from others")],
        license="Modified BSD, with few exceptions", commercial_use="Allowed", os=["Windows 10 or later", "Linux", "macOS (Homebrew)", "BSD"], formats_in=["SPICE netlist (.cir)", "Model library (.lib)"], formats_out=["Raw file (.raw)", "Text"],
        dialects=["ngspice", "PSpice (mode ps)", "LTspice (mode lt, only a part of its functions)", "HSPICE (mode hs)", "Spectre (mode spe)", "KiCad (mode ki)"],
        analyses=[OP, DC, AC, TRAN, NOISE, "Transfer function", "Pole-zero", "Distortion", "Sensitivity", SP, "Periodic steady state (experimental)"], models="SPICE models, and many made for PSpice, LTspice and HSPICE", netlist="Its own input format",
        automation="Dagsmith runs it as a library or a program, in a process of its own", cli="ngspice -b file.cir, with -r for a raw file", gui_automation="Not needed", result_formats=["Raw file, binary or text (.raw)", "Text from .print and .meas"],
        limitations=["Results are only as good as the models", "It works from text. KiCad can draw a circuit for it", "Dagsmith's own runs accept no digital (A) parts"], install="It comes with KiCad: winget install KiCad.KiCad"),
    _tool("ltspice", "LTspice", "Analog Devices", "spice", 1, "Analog and switching supply circuits, with models of Analog Devices parts", [
        (f"{ADI}ai_ref/LTSPICE-QUICKSTART.html", "License: free, called without license or limits. Automation: the command line switches and file types"),
        (ADI, "License: the program is proprietary, and its terms are on the maker's website"),
        ("https://ltwiki.org/LTspiceHelpXVII/LTspiceHelp/html/License_Agreement_Disclaimer.htm", "Commercial use, older version XVII: general circuit simulation is allowed. Chip makers may not use it for their own products without permission"),
        (f"{ADI}ai_ref/SIMULATION-COMMANDS-REFERENCE.html", "The analyses"),
        ("https://github.com/analogdevicesinc/ltspice-reference/blob/main/ai_ref/DEVICE-MODELS-GUIDE.md", "Which models work elsewhere, and which do not"),
        ("https://physicslabs.colorado.edu/courses/phys-3330/resources/ltspice/", "Systems, from a university and not the maker: Windows 10 and 11, macOS 14 or later")],
        license="Proprietary, free of charge", commercial_use="Not confirmed for the current version: the maker's license page did not open. The older XVII license allows general simulation, but limits chip makers", os=["Windows 10 and 11", "macOS 14 or later"],
        formats_in=["Schematic (.asc)", "SPICE netlist (.net, .cir, .sp)"], formats_out=["Netlist (.net)", "Board netlists", "Sound file (.wav)"], dialects=["LTspice"], analyses=[OP, DC, AC, TRAN, NOISE, "Transfer function", "Fourier", "Frequency response of switching supplies (FRA)", "Network parameters (.net)"],
        models="SPICE models. Generic PSpice models work, but slower", netlist="Reads and writes text netlists", automation="Dagsmith has an adapter for its batch mode. It was only tested with stand-in files", cli="LTspice.exe -b file.cir runs without its window, -netlist writes a netlist",
        result_formats=["Raw file (.raw)", "Log (.log)"], limitations=["Its models of switching regulators do not work in other simulators", "Read the license in the program before you use it at work"], install="Get it from analog.com/ltspice. Read its license there first"),
    _tool("qspice", "QSPICE", "Qorvo", "spice", 1, "Analog, power and mixed circuits, with blocks in C++ or Verilog", [
        ("https://www.digikey.com/en/resources/design-tools/qspice", "License and commercial use, from a distributor: free for commercial use. Windows 11 or 64-bit Windows 10, and the main analyses"),
        ("https://github.com/Qorvo/PyQSPICE", "License: Qorvo gives the simulator at no cost. Automation: Qorvo's own Python package that starts it and reads its results"),
        ("https://github.com/Qorvo/PyQSPICE/blob/main/src/PyQSPICE/qspice.py", "Automation: how QUX.exe and QSPICE64.exe are called, and the files .qsch, .cir and .qraw"),
        ("https://forum.qorvo.com/t/running-qspice-from-command-line/14182", "Automation: its author names QSPICE64.exe and QSPICE80.exe for the command line")],
        license="Free of charge. The license text itself was not read: Qorvo's page refused the request", commercial_use="Allowed, according to a distributor", os=["Windows 11", "Windows 10, 64-bit"], formats_in=["Schematic (.qsch)", "Netlist (.cir)"], formats_out=["Netlist (.cir)", "CSV"], dialects=["QSPICE"],
        analyses=[OP, TRAN, AC], models="Qorvo parts, models made from datasheet values, and blocks in C++ and Verilog", netlist="Text netlist. QUX.exe -Netlist writes it from a schematic", automation="Dagsmith has an adapter for its command line. It was only tested with stand-in files",
        cli="QSPICE64.exe file.cir. QUX.exe turns schematics into netlists and results into CSV", result_formats=["Raw file (.qraw)", "CSV"], limitations=["How it differs from other SPICE dialects is not confirmed", "Only Windows is confirmed"], install="Get it from Qorvo's website"),
    _tool("proteus", "Proteus", "Labcenter Electronics", "eda", 1, "Schematics, boards, and firmware running inside a simulated circuit", [
        (f"{LABCENTER}buy/", "License: sold as modules and seats, with a free demo"),
        (f"{LABCENTER}faq/", "License: it keeps working without a support contract. Systems: Windows 10 or a supported 64-bit Windows, no ARM processors. Factory files per level"),
        (f"{LABCENTER}simulation/", "Firmware together with a mixed circuit. Frequency, noise, distortion and sweep analyses are an extra option. Automation: none is named"),
        (f"{LABCENTER}microprocessors/", "The processor families and boards"), (f"{LABCENTER}products/proteus-vsm-for-arduino-avr/", "The exact chips of the Arduino package, HEX files, and its limits"),
        (f"{LABCENTER}products/proteus-vsm-for-micropython/", "ESP32-S3 and Pico with MicroPython, and what is missing"), (f"{LABCENTER}pcb/", "Board formats in and out")],
        license="Commercial, paid per module and seat. There is a free demo", commercial_use="There is a commercial price list. The license text was not read", os=["Windows 10 or later, 64-bit, not on ARM"], formats_in=["Firmware (HEX)", "PADS ASCII parts", "BSDL", "STEP", "IGES"],
        formats_out=["Gerber X2 and RS274X", "Drill files", "ODB++ (level 2 or higher)", "IPC-D-356", "STEP", "IDF", "STL"], analyses=["Interactive over time", f"{AC}, extra option", f"{NOISE}, extra option", "Distortion, extra option", "Sweeps, extra option"],
        models="SPICE models and its own processor models", limitations=["Processors are sold in packages", "ESP32-S3 is confirmed only for MicroPython, not for firmware in C++"], install="Buy it or get the demo from labcenter.com"),
    _tool("simetrix", "SIMetrix", "SIMetrix Technologies", "spice", 2, "Analog and mixed circuits, with its own SPICE engine", [
        (f"{SIMETRIX}eula.html", "License and commercial use: allowed with portable and network licenses, not with education licenses, and never as a service for others"),
        (f"{SIMETRIX}downloads/download-elements.html", "License: the free Elements version may be used for business. Its limits are here, and it has no command line"),
        (f"{SIMPLIS}user_manual/topics/sundrytopics_simetrixcommandlineparameters.htm", "Automation: SIMetrix.exe can run a script when it starts"),
        (f"{SIMETRIX}Files/manuals/9.4/SimulatorReference.pdf", "The analyses, and how it reads PSpice and HSPICE netlists"), (f"{SIMPLIS}user_manual/topics/schematiceditor_ltspicecompatibility.htm", "It loads LTspice XVII schematics"),
        (f"{SIMETRIX}support/system-requirements.html", "Systems: Windows 11 and 64-bit Windows 10")],
        license="Commercial. The Elements version is free, with limits", commercial_use="Allowed, also with Elements. Not with an education license", os=["Windows 11", "Windows 10, 64-bit"], formats_in=["SIMetrix schematics and netlists", "PSpice and HSPICE netlists", "LTspice XVII schematic (.asc)"],
        dialects=["SIMetrix", "PSpice", "HSPICE", "LTspice (part)"], analyses=[OP, DC, AC, TRAN, NOISE, "Transfer function", "Sensitivity", "Monte Carlo"], models="Most SPICE 2, PSpice and HSPICE models. Verilog-A in the Pro and Elite versions", netlist="Text netlist. A first line can name the dialect",
        automation="Its own script language. Dagsmith has no adapter", cli="SIMetrix.exe [schematic] [/s script] [/i]. Not in the free Elements version",
        limitations=["Elements stops at 750 nodes and has no command line. User scripts work there for 30 days", "Encrypted LTspice models do not work"], install="Elements is on simetrix.co.uk under Downloads"),
    _tool("simplis", "SIMPLIS", "SIMPLIS Technologies", "power", 2, "Switching power supplies and their control loops. It has its own engine and is not a SPICE simulator", [
        (f"{SIMPLIS}what_is_simplis/topics/what_is_simplis.htm", "Its engine works with straight line pieces instead of solving curved equations as SPICE does"),
        ("https://www.simplistechnologies.com/product/simplis", "Its analyses, and that it converts SPICE models of transistors and diodes"),
        (f"{SIMETRIX}eula.html", "License and commercial use: the same agreement as SIMetrix"), (f"{SIMETRIX}downloads/download-elements.html", "License: the free Elements version may be used for business, and how small its circuits must be"),
        (f"{SIMPLIS}user_manual/topics/sundrytopics_simetrixcommandlineparameters.htm", "Automation: it starts through SIMetrix.exe, which can run a script"), (f"{SIMETRIX}support/system-requirements.html", "Systems: Windows 11 and 64-bit Windows 10")],
        license="Commercial. The Elements version is free, with limits", commercial_use="Allowed, also with Elements. Not with an education license", os=["Windows 11", "Windows 10, 64-bit"], formats_in=["SIMetrix/SIMPLIS schematics"], dialects=["Its own. It is not a SPICE dialect"],
        analyses=[TRAN, "Periodic operating point (POP)", f"{AC} on the switching circuit"], models="Its own models of straight line pieces. It converts some SPICE models of transistors and diodes", netlist="Its own. A SPICE netlist does not run in it",
        automation="Through the script language of SIMetrix. Dagsmith has no adapter", cli="Through SIMetrix.exe [/s script]. Not in the free Elements version",
        limitations=["It is found through SIMetrix.exe, which it shares. Whether your license includes SIMPLIS is not checked", "Elements allows 15 state variables, 10 coils and capacitors, and 6 switches", "Results of SIMetrix and SIMPLIS come from two engines. A check of one says nothing about the other"],
        install="It comes with SIMetrix/SIMPLIS from simetrix.co.uk"),
    _tool("tina-ti", "TINA-TI", "Texas Instruments and DesignSoft", "spice", 2, "Circuits with models of Texas Instruments parts", [
        ("https://www.ti.com/tool/TINA-TI", "License: a complimentary version of DesignSoft's TINA. No terms for commercial use are on the page"),
        ("https://www.ti.com/lit/ug/sbou052a/sbou052a.pdf", "The analyses. Systems: this old guide names Windows 98 to XP. Automation: it describes only the menus"), ("https://www.ti.com/lit/an/slva527/slva527.pdf", "It imports SPICE netlists that are not encrypted")],
        license="Free of charge. The license text was not read", os=["Windows (the guide names versions up to XP, newer ones are not confirmed)"], formats_in=["SPICE netlist (.cir, .lib, .mod)"], analyses=[OP, DC, AC, TRAN, NOISE, "Fourier"], models="Texas Instruments parts, and imported SPICE models that are not encrypted",
        netlist="Imports SPICE netlists through a menu", limitations=["It is a limited version of TINA. What is said of the full TINA, such as microcontrollers, is not confirmed for it"], install="Get it from ti.com/tool/TINA-TI. TI checks export rules first"),
    _tool("simulide", "SimulIDE", "SimulIDE project", "interactive", 2, "Small microcontroller circuits that run while you watch", [
        (SIMULIDE, "License: AGPL version 3"), OSD, (f"{SIMULIDE}mcus/", "The processor families, and how firmware (.hex) is loaded"), (f"{SIMULIDE}compiler/", "Automation: it starts compilers from its editor. No command line of its own is named"),
        (f"{SIMULIDE}simulidekb/", "How its engine works by events"), (f"{SIMULIDE}downloads/", "Version 1 is the stable one, version 2 is still in development")],
        license="AGPL version 3", commercial_use="Allowed", formats_in=["Firmware (.hex)"], analyses=["Interactive over time"], models="Its own", limitations=["Its list of processors names AVR, PIC, I51 and Arduino. ESP32 is not on it"],
        install="Get it from simulide.com. Dagsmith does not find it in a folder of your own choice"),
    _tool("qucs-s", "Qucs-S", "Qucs-S project", "spice", 3, "A window for ngspice, Xyce and QucsatorRF, also for radio circuits", [
        ("https://github.com/ra3xdh/qucs_s", "License: GPL version 2"), OSD, ("https://raw.githubusercontent.com/ra3xdh/qucs_s/current/qucs/main.cpp", "Automation: the command line options in its source code"), ("https://ra3xdh.github.io/", "Systems, simulators and analyses of version 26.2.0")],
        license="GPL version 2", commercial_use="Allowed", os=["Windows, 64-bit", "Linux", "macOS", "FreeBSD"], formats_in=["Qucs schematic"], formats_out=["Netlists: Qucs, ngspice, Xyce, CDL", "PDF", "PNG", "SVG", "EPS"], dialects=["Those of the simulator it starts"],
        analyses=[OP, DC, AC, TRAN, NOISE, SP, "Harmonic balance (Xyce, QucsatorRF)", "Distortion", "Pole-zero", "Sensitivity", "FFT"], models="SPICE models", netlist="Writes one for the simulator you choose", automation="Its command line. Dagsmith has no adapter",
        cli="qucs-s -n -i schematic -o netlist, with --ngspice or --xyce, and --run to simulate", limitations=["It needs a simulator next to it. ngspice is the one it recommends", "Harmonic balance does not work with ngspice"], install="Get it from ra3xdh.github.io"),
    _tool("qucs", "Qucs", "Qucs project", "spice", 3, "The older project that Qucs-S comes from", [
        ("https://qucs.sourceforge.net/", "License: GPL. Automation: qucsator is its simulator for the command line. The newest version there is 0.0.19 of January 2017"), OSD],
        license="GPL", commercial_use="Allowed", os=["Linux", "Windows", "macOS", "BSD"], formats_in=["Qucs netlist"], formats_out=["Qucs dataset"], dialects=["Its own. It is not a SPICE dialect"], analyses=[DC, AC, TRAN, NOISE, SP], models="Its own. It can import SPICE models",
        netlist="Its own", automation="Through qucsator. Dagsmith has no adapter", cli="qucsator reads a netlist and writes a dataset", result_formats=["Qucs dataset"], limitations=["No new version since 2017 on its own page. Qucs-S is the newer choice"], install="Prefer Qucs-S"),
    _tool("falstad", "Falstad / CircuitJS", "Paul Falstad and Iain Sharp", "interactive", 3, "See currents and voltages move in a small circuit, in the browser", [
        ("https://github.com/pfalstad/circuitjs1", "License: GPL version 2 or later. It can also be built as an offline program"), OSD, ("https://github.com/pfalstad/circuitjs1/blob/master/ts/jsinterface.html", "Automation: a JavaScript interface for a page on the same server"),
        ("https://www.falstad.com/circuit/directions.html", "Export, ideal parts and the time step"), ("https://www.falstad.com/circuit/avr8js/", "A separate demo with Arduino code")],
        license="GPL version 2 or later", commercial_use="Allowed", os=["Any browser"], formats_in=["Its own text"], formats_out=["Its own text", "Link", "SVG"], dialects=["None. It reads no SPICE netlist that is confirmed"], analyses=["Interactive over time"], models="Mostly ideal parts",
        netlist="Its own text", automation="A JavaScript interface, only when you host it yourself. Dagsmith has no adapter", cli="None. It runs in the browser", limitations=["Many parts are ideal, and a large time step makes results wrong"], install="Nothing to install: falstad.com/circuit"),
    _tool("circuitlab", "CircuitLab", "CircuitLab", "interactive", 3, "Draw and simulate analog and simple digital circuits in the browser", [
        ("https://www.circuitlab.com/docs/faq/", "License and commercial use: only the Pro and Enterprise plans allow it, apart from a trial. Schematics do not go to or from other tools"),
        ("https://www.circuitlab.com/", "Mixed simulation and picture formats. Automation: none is named"), ("https://www.circuitlab.com/docs/the-basics/", "The analyses")],
        license="A paid online service", commercial_use="Only with the Pro or Enterprise plan", os=["Any browser"], formats_in=["None from other tools"], formats_out=["PDF", "PNG", "EPS", "SVG"], dialects=["None. It exchanges no netlists"], analyses=[OP, DC, TRAN, AC], models="Its own, similar to SPICE",
        netlist="No import and no export", cli="None. It runs in the browser", limitations=["You cannot move a schematic to another tool"], install="Nothing to install: circuitlab.com"),
    _tool("tinkercad", "Tinkercad Circuits", "Autodesk", "interactive", 3, "First steps with Arduino and micro:bit in the browser", [
        ("https://www.tinkercad.com/circuits", "What it is for. License: this page gives no terms for commercial use"), (f"{TINKERCAD}circuits-microcontrollers", "Boards: micro:bit and Arduino. Automation: none is named"),
        (f"{TINKERCAD}exporting-circuits", "Exports: Arduino code (.ino) and a board file (.brd)"), (BLUEGRAYS, "From others, not Autodesk: only the Uno R3, ATtiny and micro:bit, no ESP32, ideal parts")],
        license="An online service of Autodesk. Its terms were not read", os=["Any browser"], formats_in=["None that is confirmed"], formats_out=["Arduino code (.ino)", "Eagle board (.brd)"], dialects=["None that is confirmed"], analyses=["Interactive over time"], models="Its own, ideal parts according to others",
        cli="None. It runs in the browser", limitations=["There is no ESP32, according to others", "Your circuit is stored online, according to others"], install="Nothing to install: tinkercad.com"),
    _tool("everycircuit", "EveryCircuit", "EveryCircuit", "interactive", 4, "Animated small circuits on a phone or in the browser", [
        ("https://everycircuit.com/termsofuse", "License and commercial use: for personal use only, unless they agree in writing"), ("https://everycircuit.com/", "Systems, prices and simulations. Automation: none is named")],
        license="Proprietary service. Free for your own circuits up to 5 parts", commercial_use="Not allowed without their written permission", os=["Any browser", "Android", "iOS"], analyses=["Interactive over time", AC, DC], models="Its own", cli="None. It runs in the browser or on a phone",
        limitations=["The free version stops at 5 parts in your own circuit", "Personal use only"], install="Nothing to install: everycircuit.com"),
    _tool("crumb", "CRUMB", "Mike Bushell", "interactive", 4, "Small circuits in 3D", [
        ("https://store.steampowered.com/app/2198800/CRUMB_Circuit_Simulator/", "License: sold on Steam. Its page gives no terms for commercial use. Systems: Windows"),
        ("https://www.crumbsim.com/", "What the coming CRUMB Advanced is to do: AVR, ESP32 and Pico. Automation: none is named"), ("https://store.steampowered.com/app/5169160/CRUMB_Advanced/", "CRUMB Advanced is planned for 8 January 2027")],
        license="Proprietary, sold on Steam", os=["Windows"], analyses=["Interactive over time"], models="Its own", limitations=["CRUMB Advanced with ESP32 is announced, not released"], install="Buy it on Steam"),
    _tool("microcap", "Micro-Cap 12", "Spectrum Software (closed)", "spice", 4, "Analog and digital circuits, and old Micro-Cap files", [
        (f"{SPECTRUM}download/download.shtm", "License: versions 10, 11 and 12 are free and need no key"), ("https://en.wikipedia.org/wiki/Micro-Cap", "From others: the maker closed in July 2019. There are no updates and no support. Systems: up to Windows 10"),
        ("https://hackaday.com/2020/01/08/commercial-circuit-simulator-goes-free/", "From others: the maker closed in 2019 and the program became free"), (f"{SPECTRUM}down/ug12.pdf", "Automation: batch files on the command line, and the analyses they can run"),
        (f"{SPECTRUM}down/rm12.pdf", "Its files, SPICE dialects and noise simulation")],
        license="Proprietary, free of charge, no key", commercial_use="Not confirmed. The download page names no limit, and the license text was not read", os=["Windows up to 10", "Windows 11 is not confirmed"], formats_in=["Micro-Cap schematic (.cir, not a netlist)", "SPICE netlist (.ckt)"], formats_out=["SPICE netlists of several dialects"],
        dialects=["SPICE2G", "PSpice (many extensions)", "SPICE3", "HSPICE (some extensions)"], analyses=[OP, DC, AC, TRAN, NOISE, "Transfer function", "Distortion", "Stability", "Worst case", "Monte Carlo"], models="SPICE models", netlist="Reads and writes SPICE text",
        automation="Batch files. Dagsmith has no adapter", cli="MC12 @BATCH.BAT, with /T, /A or /D for each circuit", limitations=["The maker is closed: no updates and no support", "A .cir file of Micro-Cap is a schematic. Other tools mean a netlist by .cir"], install="The free download is still on spectrum-soft.com. Nobody checked its installer here"),
    _tool("altium", "Altium Designer", "Altium", "eda", 4, "Professional schematics and boards", [
        ("https://www.altium.com/documentation/altium-designer/system-requirements", "License: it depends on the Altium solution or term you have. Systems: Windows 11, and Windows 10 for now"),
        ("https://www.altium.com/documentation/altium-designer/scripting/running-scripts", "Automation: scripts inside the program"), ("https://resources.altium.com/p/continuous-integration-implementation-using-altium-designer", "Automation: Altium's example of starting a script from the command line, with version 19"),
        ("https://www.altium.com/documentation/altium-designer/mixed-signal-circuit-simulation-ad", "Simulation, and which PSpice and LTspice models it reads"), ("https://www.altium.com/documentation/altium-designer/kicad-import", "It imports KiCad designs"),
        ("https://www.altium.com/altium-designer", "It makes manufacturing files. The page names no format")],
        license="Commercial. Dagsmith assumes that you have no license", commercial_use="Needs a paid Altium solution", os=["Windows 11, 64-bit", "Windows 10, 64-bit (not recommended)"], formats_in=["KiCad schematics, boards and libraries", "Models (.mdl, .ckt, .lib, .cir)"], formats_out=["Manufacturing files (formats not confirmed)"],
        dialects=["PSpice", "LTspice (without its A parts)"], analyses=[TRAN, AC], models="PSpice and LTspice models", automation="Scripts. Dagsmith has no adapter", cli="X2.EXE -RScriptingSystem:RunScript(...), shown by Altium for version 19", limitations=["You need a paid license"], install="Buy it from Altium"),
]
BY_ID = {t["id"]: t for t in TOOLS}
BROWSER = {"falstad", "circuitlab", "tinkercad", "everycircuit"}
FILES = {  # below the usual install folders. SIMPLIS has no program of its own
    "proteus": ["Labcenter Electronics/Proteus*/BIN/PDS.EXE"], "simetrix": ["SIMetrix*/bin64/SIMetrix.exe"], "simplis": ["SIMetrix*/bin64/SIMetrix.exe"], "tina-ti": ["DesignSoft/Tina*TI*/TINA.EXE"],
    "simulide": ["SimulIDE*/simulide.exe", "SimulIDE*/bin/simulide.exe"], "qucs-s": ["Qucs-S*/bin/qucs-s.exe"], "qucs": ["Qucs*/bin/qucs.exe"], "crumb": ["Steam/steamapps/common/CRUMB*/CRUMB*.exe"], "microcap": ["MC12/mc12*.exe"], "altium": ["Altium/AD*/X2.EXE"]}


_goal = lambda measures: {(m["name"], m["expected"], m["tolerance_percent"]) for m in measures or [] if m.get("expected") is not None}
KNOWN = {e["id"]: _goal(e["measures"]) for e in EXAMPLES}  # what each example must give


# --- what is really here ---

def _roots() -> list[Path]:
    e = os.environ
    return [Path(p) for p in (e.get("PROGRAMFILES"), e.get("PROGRAMFILES(X86)"), e.get("LOCALAPPDATA") and e["LOCALAPPDATA"] + "/Programs", e.get("SYSTEMDRIVE") and e["SYSTEMDRIVE"] + "/") if p]


def file_version(path: str) -> str:
    """The version that Windows keeps inside a program file. The program is not started."""
    if sys.platform != "win32":
        return ""
    api = ctypes.WinDLL("version")
    size = api.GetFileVersionInfoSizeW(path, None)
    data, at, length = ctypes.create_string_buffer(size), ctypes.c_void_p(), ctypes.c_uint()
    if not size or not api.GetFileVersionInfoW(path, 0, size, data) or not api.VerQueryValueW(data, "\\", ctypes.byref(at), ctypes.byref(length)) or length.value < 16:
        return ""
    high, low = ctypes.cast(at, ctypes.POINTER(ctypes.c_uint32))[2:4]  # dwFileVersionMS and dwFileVersionLS
    return f"{high >> 16}.{high & 0xffff}.{low >> 16}.{low & 0xffff}" if high or low else ""


def look(id: str) -> tuple[str, str, str]:
    """Path, version and a problem, if there is one. Only KiCad and ngspice are started, by capabilities.py."""
    if id in BROWSER:
        return "", "", ""
    if id in ("kicad", "ngspice"):
        found = eda.find(id)
        return found.path, found.version, found.help if found.status == "error" else ""
    if id in spice.ADAPTERS:
        try:
            path, version = spice.find(id)
        except spice.Refused:
            return "", "", ""
    else:
        path, version = str(max((f for root in _roots() for p in FILES[id] for f in root.glob(p)), default="")), ""
    return path, version or (file_version(path) if path else ""), ""


def seen(db: Session, versions: dict[str, str]) -> dict:
    """What the database proves: the newest self-tests, the examples that were run, and the projects that used a tool by themselves. Only what was done with the version that is installed now."""
    checks = {c.tool: c for c in db.scalars(select(ToolCheck).where(ToolCheck.id.in_(select(func.max(ToolCheck.id)).group_by(ToolCheck.tool))))}
    examples: dict[str, dict[str, bool]] = {}
    if (run := getattr(tables, "ElectronicsRun", None)) is not None:
        try:
            for simulator, version, example, status, measured in db.execute(select(run.simulator, run.version, run.example, run.status, run.measurements).where(run.example.is_not(None)).order_by(run.at)):
                if version.split(" ")[0] != versions.get(simulator):
                    continue
                if status == "ran" and _goal(measured) != KNOWN.get(example):
                    continue  # someone changed what the example must give, so it proves nothing
                examples.setdefault(simulator, {})[example] = status == "ran" and all(m["result"] != "fail" for m in measured)  # the newest run of an example counts
        except DatabaseError:
            db.rollback()  # the table is not there yet
    reports = lambda key, status: db.scalars(select(Artifact.content[key]["tool"].as_string()).where(Artifact.type == "SimulationReport", Artifact.content[key]["status"].as_string() == status))
    part = lambda key, status, id: sum(versions.get(id) in (tool or "").split() for tool in reports(key, status))
    return {"checks": checks, "examples": examples, "projects": {"ngspice": part("circuit", "ran", "ngspice"), "kicad": part("kicad", "checked", "kicad")}}


def judge(id: str, path: str, version: str, problem: str, proof: dict) -> tuple[int, str]:
    """The state and why. Each step needs all steps before it."""
    if id in BROWSER:
        return 1, "Nothing is installed, because it runs in the browser. Dagsmith does not drive it."
    check, runs, used = proof["checks"].get(id), proof["examples"].get(id, {}), proof["projects"].get(id, 0)
    good = sum(runs.values())
    tested = bool(check and check.ok and check.version == version)
    sample = (bool(used), "Dagsmith runs no simulation in KiCad, so a project's checked schematic counts as the sample too", "No project has a schematic that KiCad checked without errors") if id == "kicad" else (
        bool(runs) and good == len(runs), f"{good} example circuits ran and agreed with their formulas", f"Of {len(runs)} example circuits, {len(runs) - good} did not agree at the newest run" if runs else "No example circuit was run with it yet")
    steps = [
        (bool(path), f"Its file is at {path}", "Its file is not in the usual install folders. Other folders were not searched"),
        (bool(version) and not problem, f"Its version is {version}", f"Its version could not be read{f': {problem}' if problem else ''}"),
        (id == "kicad" or id in spice.ADAPTERS, "Dagsmith has an adapter for it", "Dagsmith has no adapter for it, so it cannot start it"),
        (tested, "Its newest self-test passed", "It has no self-test result yet" if not check else "Its newest self-test failed" if not check.ok else f"Its newest self-test was with version {check.version}. Test it again"),
        sample,
        (bool(used), f"{used} project reports used it without help", "No project has used it by itself yet")]
    state, said = 1, []
    for ok, yes, no in steps:
        said.append(yes if ok else no)
        if not ok:
            break
        state += 1
    else:
        said.append("Nobody has shown that it is ready for production, so it stops here")
    return state, ". ".join(said) + "."


def registry(db: Session) -> list[dict]:
    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(look, BY_ID))
    proof = seen(db, {id: version for id, (_, version, _) in zip(BY_ID, found)})
    out = []
    for tool, (path, version, problem) in zip(TOOLS, found):
        state, why = judge(tool["id"], path, version, problem, proof)
        check = proof["checks"].get(tool["id"])
        out.append(tool | {"state": state, "state_proof": why, "version": version, "path": path,
                           "last_check": check and {"at": check.at.isoformat().removesuffix("+00:00") + "Z", "ok": check.ok, "detail": check.detail}})
    return out


# --- which processor runs in which tool ---

PROCESSORS = [  # how people write it, and one name for it
    (r"(?:arduino)?nanoesp32", "Arduino Nano ESP32"), (r"esp32([schp]\d+).*", r"ESP32-\1"), (r"esp32(?:wroom|wrover|d0wd|dev|solo|mini|pico|v\d).*|esp32", "ESP32"), (r"esp8266.*|nodemcu", "ESP8266"),
    (r"atmega328p.*|(?:arduino)?uno(?:r3|rev3)?", "ATmega328P"), (r"(atmega|attiny)(\d+[a-z]*)", r"\1\2"), (r"stm32f103c8.*|(?:stm32)?bluepill", "STM32F103C8"), (r"(?:raspberrypi)?picow?", "Raspberry Pi Pico"), (r"(?:bbc)?microbit.*", "micro:bit")]
UNO = "https://docs.arduino.cc/hardware/uno-rev3/"
_VSM, _MPY, _MCUS = f"{LABCENTER}products/proteus-vsm-for-arduino-avr/", f"{LABCENTER}products/proteus-vsm-for-micropython/", f"{SIMULIDE}mcus/"
SUPPORT = {  # tool: (processor, level, what is known, source). The first line that fits counts, and no line means not confirmed
    "proteus": [(r"ATmega328P", "supported", f"The maker lists the ATMEGA328 and the Arduino Uno, which has an ATmega328P ({UNO})", _VSM), (r"atmega(328|168|2560)", "supported", "The maker lists this chip", _VSM), (r"STM32F103C8", "supported", "The maker lists the STM32F103C8T6", _VSM),
                (r"ESP32-S3|Arduino Nano ESP32", "partly", "The maker lists it for MicroPython only. Firmware in C++ is not confirmed. Bluetooth, DAC, I2S, touch and more are missing", _MPY), (r"Raspberry Pi Pico", "partly", "The maker lists it for MicroPython. Bluetooth, I2S and rp2 are missing", _MPY)],
    "simulide": [(r"atmega.*|attiny.*", "partly", "The maker lists the AVR and Arduino families, but this page does not name the exact chip", _MCUS), (r"pic\d.*", "partly", "The maker lists the PIC family, but this page does not name the exact chip", _MCUS),
                 (r"esp.*|stm32.*|Arduino Nano ESP32|Raspberry Pi Pico|micro:bit", "no", "It is not on the maker's list, which names AVR, PIC, I51 and Arduino", _MCUS)],
    "tinkercad": [(r"ATmega328P", "supported", f"The maker lists Arduino, and others name the Uno R3, which has an ATmega328P ({UNO})", f"{TINKERCAD}circuits-microcontrollers"), (r"micro:bit", "supported", "The maker lists it", f"{TINKERCAD}circuits-microcontrollers"),
                  (r"attiny.*", "partly", "Others say that it has an ATtiny. They do not name the exact chip", BLUEGRAYS), (r"esp.*|Raspberry Pi Pico|Arduino Nano ESP32", "no", "Others say that it is missing", BLUEGRAYS)],
    "crumb": [(r"ESP32|Raspberry Pi Pico", "no", "It is announced for CRUMB Advanced, which is not released yet", "https://www.crumbsim.com/")],
}
LEVELS = {"supported": 0, "partly": 1, "unconfirmed": 2, "no": 3}


def processor(text: str) -> str:
    bare = re.sub(r"[^a-z0-9]", "", text.lower())
    for pattern, name in PROCESSORS:
        if m := re.fullmatch(pattern, bare):
            made = m.expand(name)
            return made.upper() if made.startswith("ESP32-") else made
    return text.strip()


def runs_on(tool: str, mcu: str) -> tuple[str, str]:
    for pattern, level, what, url in SUPPORT.get(tool, []):
        if re.fullmatch(pattern, mcu, re.I):
            return level, f"{what}. Source: {url}"
    return "unconfirmed", f"No page that was read confirms that {BY_ID[tool]['name']} runs firmware of the {mcu}"


# --- fixed rules to choose ---

TASKS = {  # best first, each with its reason
    "analog": {"ngspice": "Dagsmith can run it for you, and its runs are kept", "ltspice": "It has many models and a schematic editor", "qspice": "A free simulator with a schematic editor", "simetrix": "It reads PSpice and HSPICE netlists"},
    "mixed": {"qspice": "Digital blocks can be written in C++ or Verilog", "ngspice": "It simulates digital parts by events next to the analog ones", "simetrix": "It has digital gates, and Verilog in the bigger versions", "microcap": "It simulates analog and digital parts together"},
    "switching": {"simplis": "Its engine is made for switching supplies, and it finds the steady state and the loop response", "qspice": "It comes with Qorvo's power and SiC parts", "ltspice": "It has models of switching regulators and a loop analysis", "ngspice": "It simulates the switching over time"},
    "pcb": {"kicad": "It draws schematics and boards, is free, and has a command line", "proteus": "It draws schematics and boards, and exports factory files", "altium": "A professional tool, if you have a license"},
    "cosim": {"proteus": "Its maker describes firmware running together with a mixed circuit", "simulide": "It loads a .hex file into a chip in a circuit", "tinkercad": "It runs Arduino code with simple parts"},
    "mcu_basic": {"simulide": "It loads a .hex file into a chip in a small circuit", "tinkercad": "It needs no installation and runs Arduino code", "proteus": "It covers more chips, but costs money", "crumb": "Circuits in 3D, for learning"},
    "interactive": {"falstad": "It shows currents and voltages while they change, and is open source", "simulide": "It adds chips that you can program", "everycircuit": "It works on a phone too", "circuitlab": "It also has plots over time and frequency", "crumb": "Circuits in 3D"},
    "rf": {"qucs-s": "It has S-parameters, and harmonic balance with Xyce or QucsatorRF", "ngspice": "It has an S-parameter analysis", "qucs": "It has S-parameters, but no new version since 2017"},
    "ti_models": {"tina-ti": "It comes from Texas Instruments with models of its parts", "ngspice": "It reads many PSpice models that are not encrypted", "simetrix": "It reads PSpice models"},
    "microcap": {"microcap": "Only Micro-Cap is confirmed to open its own schematics"},
    "browser": {"circuitlab": "It has the most analyses of the tools that need only a browser", "falstad": "It is free and open source", "tinkercad": "It adds Arduino and micro:bit", "everycircuit": "Animated circuits"},
}
SPICE_TASKS = {"analog", "switching"}  # Dagsmith's own runs refuse digital parts and have no S-parameters
CAUTIONS = {("ngspice", "mixed"): "Dagsmith's own runs refuse digital parts, so you must start ngspice yourself for this", ("ngspice", "rf"): "Dagsmith's own runs have no S-parameters, so you must start ngspice yourself for this",
            ("kicad", "pcb"): "Dagsmith only writes a schematic and has KiCad check it. You draw the board yourself in KiCad"}
ALTERNATIVE = ("Test it in parts instead. First run Dagsmith's own logic tests: they run the decisions of the firmware on this PC, without the chip. Then simulate the analog circuit alone in ngspice, with a voltage source in place of each pin. "
               "At the end, test the real board on the bench with a current limit, and measure.")
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]


class Wish(BaseModel):
    task: Literal["analog", "mixed", "switching", "pcb", "cosim", "mcu_basic", "interactive", "rf", "ti_models", "microcap", "browser"]
    analyses: list[Literal["op", "dc", "tran", "ac", "noise"]] = Field(default=[], max_length=5)
    formats: list[Short] = Field(default=[], max_length=20)
    mcu: Short | None = None
    simulator: Short | None = None


def advise(wish: Wish, tools: dict[str, dict]) -> dict:
    task, mcu = TASKS[wish.task], ""
    if firmware := wish.task in ("cosim", "mcu_basic"):
        mcu = processor(wish.mcu or "")

    def choice(id: str) -> tuple[int, dict]:
        t, reasons, cautions = tools[id], [], []
        if id == wish.simulator:
            reasons.append("You chose it")
            if id not in task:
                cautions.append(f"It is not on Dagsmith's list for this task. It is for: {t['scope']}")
        if id in task:
            reasons.append(task[id])
        unmet = [WORDS[a] for a in dict.fromkeys(wish.analyses) if not any(x.startswith(WORDS[a]) for x in t["analyses"])]
        text = " ".join(t["formats_in"] + t["formats_out"])
        unmet += [f"the file type {f}" for f in dict.fromkeys(wish.formats) if f and not re.search(rf"(?<!\w){re.escape(f)}(?!\w)", text, re.I)]
        cautions += [f"Not confirmed for it: {x}" for x in unmet]
        rank = len(unmet)
        if mcu:
            level, what = runs_on(id, mcu)
            (reasons if level == "supported" else cautions).append(f"{mcu}: {what}")
            rank += LEVELS[level]
        elif firmware:
            cautions.append("Name your exact processor. Not every chip works in it")
        drives = id == "kicad" and wish.task == "pcb" or id in spice.ADAPTERS and wish.task in SPICE_TASKS
        usable = t["state"] >= 6 and drives and not unmet
        if usable:
            reasons.append(f"It works on this computer: {STATES[t['state'] - 1].lower()}")
        elif id in BROWSER:
            cautions.append("You use it yourself in the browser. Dagsmith does not drive it")
        elif t["state"] < 6:
            cautions.append(f"Not usable from Dagsmith now. State {t['state']} of 8, {STATES[t['state'] - 1].lower()}")
        if note := CAUTIONS.get((id, wish.task)):
            cautions.append(note)
        return rank, {"tool": id, "name": t["name"], "state": t["state"], "usable_now": usable, "reasons": reasons, "cautions": cautions + t["limitations"]}

    ranked = [c for _, c in sorted((choice(id) for id in task if id != wish.simulator), key=lambda x: x[0])]  # a stable sort: what fits equally keeps the order of the task
    choices = ([choice(wish.simulator)[1]] if wish.simulator else []) + ranked
    ready = next((c for c in choices if c["usable_now"]), None)
    alternative = None
    if firmware:
        fits = not mcu or any(runs_on(c["tool"], mcu)[0] == "supported" for c in choices)
        alternative = ("" if fits else f"No tool here is confirmed to run firmware of the {mcu} fully. ") + "Dagsmith cannot run firmware inside a circuit simulator. " + ALTERNATIVE
    elif ready and ready is not choices[0]:
        alternative = f"{ready['name']} is the one that Dagsmith can start for this today."
    return {"choices": choices, "alternative": alternative}


@router.get("/electronics/tools")
def tools(db: Annotated[Session, Depends(session)]) -> dict:
    return {"states": STATES, "tools": registry(db)}


@router.post("/electronics/recommend")
def recommend(wish: Wish, db: Annotated[Session, Depends(session)]) -> dict:
    if wish.simulator and wish.simulator not in BY_ID:
        raise HTTPException(422, "Dagsmith does not know this simulator")
    return advise(wish, {t["id"]: t for t in registry(db)})
