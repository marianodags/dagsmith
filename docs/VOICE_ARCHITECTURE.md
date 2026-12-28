# Voice architecture

Hold to talk → speech to text → you read and correct the text → Send → the same Dagsmith Core as typed text → answer → KokoroTTS reads it aloud.

| Part | State |
|---|---|
| Hold-to-talk button, by mouse, touch, keyboard or screen reader | Built. Tested with a stand-in microphone |
| Speech to text, `faster-whisper` on the processor | Built. Not installed on this computer, so never run with a real voice. Settings shows the steps |
| Reading aloud, your own KokoroTTS server at `127.0.0.1:7860`, voice `am_liam` | Built, tried with the real server |
| Wake word | Not built |

- A recording stays in memory, on this computer, for one request. It is never saved.
- What was heard goes into the text box. It is never sent by itself.
- If KokoroTTS is not running, Dagsmith says so. There is no other voice.
- Talking, sending, stopping or leaving the page ends the sound. Only "stop" ends work.
- **A spoken command never approves anything.** The assistant has no way to approve. Creating a project by voice needs a click on Confirm.

Routes: `GET /api/voice/status`, `POST /api/voice/transcribe`, `POST /api/voice/speak`.
