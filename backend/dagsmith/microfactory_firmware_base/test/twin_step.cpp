// Runs control.h on a PC as the controller of the digital twin. It reads one line for each step and answers with one line.
// B now reason boot                                                    a start
// S now entry red green blue unknown pulses supply stop rail button hex   a step, with the received bytes in hex, or -
// Answer: state code duty servo angle ignored detail(hex, or -) sent(hex, or -)
#include <stdio.h>
#include "../include/config.h"
#include "../include/control.h"

static Control control;
static char line[8192], hex[8192], bytes[4096];

static void print(const char *data, size_t length) {
  printf(" ");
  if (!length) printf("-");
  for (size_t n = 0; n < length; n++) printf("%02x", (unsigned)(uint8_t)data[n]);
}

int main() {
  while (fgets(line, sizeof(line), stdin)) {
    unsigned long now, boot, pulses;
    int reason, stop, rail, button;
    Inputs in;
    if (sscanf(line, "B %lu %d %lu", &now, &reason, &boot) == 3) {
      control.begin((uint32_t)now, (Boot)reason, (uint32_t)boot);
      printf("ok\n");
    } else if (sscanf(line, "S %lu %d %d %d %d %d %lu %d %d %d %d %8191s", &now, &in.entry, &in.bin[0], &in.bin[1], &in.bin[2], &in.bin[3], &pulses, &in.supplyMv, &stop, &rail, &button, hex) == 12) {
      in.pulses = (uint32_t)pulses;
      in.stopClosed = stop;
      in.railOn = rail;
      in.button = button;
      unsigned value;
      for (size_t n = 0; hex[0] != '-' && sscanf(hex + 2 * n, "%2x", &value) == 1; n++) bytes[in.receivedLength++] = (char)value;
      in.received = bytes;
      const Outputs &out = control.step((uint32_t)now, in);
      printf("%s %s %d %d %d %lu", STATE_NAMES[(int)control.state()], control.code() == Code::None ? "-" : CODE_NAMES[(int)control.code()], out.duty, out.servo, out.angle, (unsigned long)control.ignored());
      print(control.detail(), strlen(control.detail()));
      print(out.tx, out.txLength);
      printf("\n");
    } else {
      printf("bad line\n");
    }
    fflush(stdout);
  }
  return 0;
}
