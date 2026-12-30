# Reachy Mini – Virtual Hat Experience
**Minimal Project Specification | v0.2**

## Objective
Demonstrate interchangeable NFC hat behavior before the physical hats arrive. Reachy Mini recognizes a picture of a hat presented on a phone, tablet, or printed card and activates the corresponding persona.

## Workflow
1. Start in the default persona.
2. Capture an image from Reachy Mini's camera.
3. Identify the hat using a vision-capable LLM with a restricted list of supported hats.
4. Emit a hat-change event and activate the corresponding persona.
5. Acknowledge activation with speech and movement.
6. Continue conversation in the active persona until another supported hat is recognized.

## Hat personas

| Hat | Persona | Activation response |
|---|---|---|
| Cowboy hat | Cowboy | Howdy, partner! |
| Graduation cap | Graduation Celebration | Congratulations, cohort 11, on completing AI Makerspace’s AI Engineering Bootcamp! You did it! |
| Hard hat | Engineer | Let's build something! |
| Santa hat | Santa | Ho, ho, ho! |
| Baseball cap | Default | I'm back to being myself. |

### AIE11 graduation celebration
- Excited head movement, celebratory antenna wiggle, and happy dance using supported robot movements.
- Enthusiastic congratulatory speech.
- Celebrate graduates' AI engineering accomplishments and encourage them to keep building.
- Optional closing line: “Now go build something awesome!”

## Architecture

```text
Reachy Mini Camera → Visual Hat Detector ─┐
                                         ├→ Hat Change Event → Persona Manager
Future NFC Reader → NFC Detector ────────┘                         │
                                                    Speech / Movement / Conversation
```

Both detectors emit the same internal event containing a supported hat identifier. The persona manager is independent of the detection mechanism.

## Functional requirements
- Capture camera frames at a configurable interval; avoid overlapping recognition requests.
- Recognize only supported hat types; ignore unknown or ambiguous images.
- Require consistent recognition before switching personas.
- Prevent repeated activation of the same persona.
- Retain the active persona after the picture is removed.
- Load persona prompts, greetings, and movements from configuration.
- Log detection results, latency, and persona transitions.
- Restore the default persona on restart.

## Technology
Python, Reachy Mini SDK, multimodal LLM, existing conversational agent where reusable, in-memory state, YAML configuration, and Python logging. No database, custom model training, web interface, or agent orchestration framework required.

## Project structure

```text
reachy-mini-virtual-hats/
├── app.py
├── detectors/
│   ├── base.py
│   └── vision.py
├── persona_manager.py
├── robot_controller.py
├── config/hats.yaml
├── evals/
│   ├── images/
│   └── golden_dataset.json
├── tests/
├── pyproject.toml
├── .env.example
└── README.md
```

## Acceptance criteria

| Test | Expected result |
|---|---|
| Present supported hat | Correct persona activates |
| Present graduation cap | AIE11 congratulatory speech and celebration |
| Keep same picture visible | No duplicate activation |
| Remove picture | Persona remains active |
| Present different hat | Persona switches |
| Present unknown object | No persona change |
| Speak after activation | Response reflects active persona |
| Simulate NFC event | Same persona activation behavior |
| Restart app | Default persona restored |

## Evaluation
Create a small golden dataset of 25 images: 15 supported hats, five unsupported hats, and five unrelated objects. Measure recognition accuracy, false activations, persona selection accuracy, and activation latency.

Proposed targets: at least 90% recognition accuracy, zero false activations on the negative test examples, 100% correct persona transitions for correctly recognized hats, and activation latency under three seconds. These are unvalidated targets.

## Future NFC integration
Add an NFC detector that maps physical tag identifiers to the existing hat-change event. Preserve the visual detector as an alternative input. Verify the actual NFC interface and SDK compatibility when the kit arrives.

## Scope and assumptions
The hat types are proposed demo examples. Physical NFC integration is out of scope for this MVP. Robot movement and conversational integration depend on the installed SDK and existing app capabilities. Estimated development time: 2–4 hours if existing conversation and movement components can be reused; not yet validated.
