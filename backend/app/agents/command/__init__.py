"""
@file backend/app/agents/command/__init__.py
@description The parts of a Nucleo command behind the orchestrator's
endpoints (app/agents/orchestrator.py):

- channels.py: input channels, deliveries, outputs, command and
  conversation ids, slash commands;
- prompt.py: the system prompt of the conversational agent;
- speech.py: text cleaned for speech and the spoken reply;
- shortcuts.py: answers given without the engine (an approval decided in a
  word, an instant command) and the lines of a parked or stopped run;
- live.py: a live command that outlives its request (Z1);
- respond.py: generate_ai_response, the call into the Aurora runtime.
"""
