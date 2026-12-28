# Voice architecture

**Not built yet.** Phase 8.

Push-to-talk → voice activity detection → speech-to-text adapter → the same Dagsmith Core as typed text → text-to-speech adapter → speaker.

- First speech-to-text candidate: `faster-whisper` (MIT). It runs on CPU with int8, includes voice activity detection and does not need FFmpeg installed. On this 4 GB GPU it competes with local models for memory, so start with a small model on the CPU.
- First text-to-speech candidate: the voices built into Windows, through the browser. No download.
- Pressing talk or saying "stop" cancels speech and the running software task.
- **A spoken command never approves a physical action.** Approval is a click in the Safety Center.
- A wake word comes only after push-to-talk is reliable.
