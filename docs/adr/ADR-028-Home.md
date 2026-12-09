# ADR-028: The home from the Control Plane (F7)

## Status
**Accepted** (2026-10-30, seventh milestone of the frontend roadmap, F7)

## Context
The MQTT home node (M15, ADR-021) works in the engine, but the interface did not show it:

- **Devices:** were declared only in a JSON file written by hand, followed by a restart.
- **Broker:** address and user were environment variables, read at start-up.
- **Commands:** started only from a run, so they always went through a model.
- **State:** ÆHub did not know what state a device was in.

## Decision
1. **Two new settings without a restart**, with the M12 mechanism: `AEHUB_MQTT_URL` and `AEHUB_MQTT_USERNAME`. They are read on every message. The password stays a keyring secret (`AEHUB_MQTT_PASSWORD`): the API only says whether it is set.
2. **Devices declared from the Control Plane.**
   - They live in a private row of `app_settings`, in the same format as the file and with the same validation rules.
   - The database is out of the agent's tools' reach: the same reason the file must sit outside the working folder. The agent cannot declare a device on a topic of its choice.
   - Every change goes to the audit as `home.devices.update` before it applies.
   - The `AEHUB_HOME_DEVICES` file still counts and is shown read-only. The agent sees both lists. An id that appears in both switches the devices off and the page says why, instead of silently picking one.
   - The home tools exist only when there is at least one device: after a change they are read again, without a restart.
3. **A command is the agent's tool, through the Tool Gateway.** `POST /api/home/devices/{id}/command` does not write to the broker directly: it calls `home_set_light`, `home_lock` or `home_unlock` with the same pipeline as a run (policy, schema, guardrail, audit). A tool switched off in TOOLS stays off from here too.
4. **Opening a door from here.** `home_unlock` is HIGH and has an explicit second step on the page.
   - Without the confirmation the API answers 428 and creates no approval request.
   - With the confirmation the Gateway opens the request for that exact call, and the API decides it at once on behalf of whoever clicked. The approval stays recorded, with requester and decider.
   - Alternative rejected: sending the user to the Approvals page. Whoever just clicked "Open" would have to approve themselves on another page, and that flow is made to resume a run, which does not exist here.
   - Voice requests and the agent's requests do not change: they open the approval and wait.
5. **A device's state.** Two pieces of information, kept apart because they are not worth the same:
   - **Last command**, from the agent or the interface. It says what was sent, not that the device obeyed, and the page says so. It lives in memory, until a restart.
   - **Read state**, only on request (`POST /api/home/devices/{id}/state`). With Zigbee2MQTT ÆHub asks on `<base>/get` and listens on `<base>`; with Tasmota it sends an empty message on `cmnd/<name>/POWER` and listens on `stat/<name>/POWER`. A *retained* state counts too. If the topic has another shape, the page says it cannot be asked.

   There is no permanent subscription: it would keep a connection and a thread open for a feature only needed while the page is open.
6. **Connection test.** `POST /api/home/broker/check` connects once and reports why it failed, never including the password.
7. **HOME interface**, in the Nucleo's style: device cards with state and commands, adding and editing, the broker with the connection test and the password (savable only in the desktop app, where the keyring is; otherwise `python scripts/aehub.py setup`).

## Consequences
- `tests/security/test_api_surface.py` lists the new routes. A command runs a tool, but only through the Gateway, and is reserved to the admin like every write of this API.
- A device with an id already in the file cannot be added; if the conflict arises later, by editing the file, the home tools stop until it is resolved.
- Interface coverage (`docs/coverage/frontend-coverage.md`) goes from 80% to 84%.
- Tests on a real broker run only in CI (Mosquitto).
