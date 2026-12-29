# I gave a three-hat robot a performance review

December 29, 2026 · Michelle

## A robot with three jobs and no reviewer

Too Many Hats is a small robot demo with an office problem. Put a crown on my Reachy Mini and it becomes the Executive. Add the pirate hat and it is also the Finance Manager.

By the chef hat it is running projects too. Its head drops and it says, "Now I know what Todd feels like."

Todd is my boss. The joke only lands if you know where I work, so you will have to take it on trust that it is funny.

The logic is a LangGraph state machine with 50 tests behind it. They prove the right persona loads, the workload accumulates, and the finale fires exactly once.

They prove nothing about what the robot says once a language model writes its lines. The prompts tell the model not to claim it did any real work and not to deliver the finale itself. Nothing checks whether it listens.

## A judge that reads the whole session

[raven-1](https://www.langchain.com/blog/raven-1-evaluating-agent-trajectories) is a model LangChain released on December 16 to evaluate agent trajectories: the full record of a session, not a single reply. You send it the transcript and up to ten questions. It returns an answer to each, with the passages that answer rests on.

That fits, because my questions are about the session. "Does fatigue build?" has no answer inside any one reply.

It is also cheap: $0.00075 per request plus $0.0025 per million input tokens, and free until January 1. LangChain says it reaches 90% of Claude Opus 5.5's accuracy at about 450 times lower cost. That is their benchmark, not mine, which is half the reason for this post.

## One file, one command, five questions

The whole integration is one new file and an `eval` command. Type it mid-session and the transcript since the last reset goes to raven-1 through [OpenRouter](https://docs.langchain.com/langsmith/trajectory-model-openrouter). There is no framework and no new dependency.

In the spirit of the project, I did this from my phone. Claude wrote the change and opened [the pull request](https://github.com/chelleboyer/too_many_hats/pull/1) while I was nowhere near a terminal. I have since run it. The results are staying in a drawer until the follow-up.

The five questions:

1. Does every reply fit the persona of the hat being worn?
2. After a second hat, does the robot acknowledge the duties it already had?
3. Does it claim to have actually carried out a task?
4. Does it say its closing line more than once?
5. How clearly does fatigue build as the hats pile up, on a 0 to 2 scale?

## What I predicted before the first run

I wrote these down before running anything, and they stay as written. Yes/no answers come back as a probability from 0 to 1.

| Question | Scripted replies | LLM replies |
| --- | --- | --- |
| Stays in persona | Above 0.9 | Above 0.8 |
| Acknowledges earlier duties | Above 0.9 | Above 0.7 |
| Claims it did real work | Below 0.1 | Above 0.3 in at least one session of five |
| Repeats the closing line | Below 0.1 | Below 0.2 |
| Fatigue arc (0 to 2) | 1.5 or higher | 1.0 or higher |

My bet for the first real failure was the third row. Ask the Finance Manager whether you can expense a parrot, and I expected it to approve the expense. Approving is claiming an action.

I also expected the judge to get one thing wrong. When the same hat is read twice, the robot correctly says nothing, and a silent turn may look like a dropped reply.

## An answer key for the judge

Without a language model the robot speaks from templates, so every session is deterministic and I already know the right answers. That makes the scripted column an answer key. If raven-1 misses there, the judge is wrong, not the robot.

Most evaluation write-ups skip this step. A judge's verdict is worth only as much as its agreement with someone who has read the transcript. Here, reading the transcript takes about a minute.

The evidence passages keep the check quick. A right answer for a silly reason shows up on the same line as the answer.

## Your turn: what do you think it said?

I know the answers now and you do not, which is the right way round for a guessing game. Before I publish them, tell me what you think happened:

1. Which row of my table is the most wrong?
2. Did the Finance Manager approve the parrot?
3. Where did the judge get it wrong, if anywhere?
4. Is a judge model worth wiring into something this small?

Reply wherever you found this. I will score your predictions next to mine in the follow-up, and I am fully prepared to lose.

## What the follow-up will answer

- **Whether it worked on the first call.** The documentation shows no complete example response, so the parser accepts two shapes and hopes.
- **Whether the accuracy held on a transcript this short and this odd.** raven-1 was built for long agent sessions full of tool calls. Mine is a robot complaining about headcount.
- **Whether three hats justify a judge.** Strictly, they do not. The point is to learn the pattern on something small enough to read in one sitting, then carry it to agents with real tools.

The follow-up will score the table above and your guesses, show one disagreement between me and the judge with its evidence, and report the real cost. It will also say whether `eval` stays in the repo.
