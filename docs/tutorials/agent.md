# An AI agent in your Studio

*Deutsch: [../de/tutorials/ki-agent.md](../de/tutorials/ki-agent.md) · [All tutorials](README.md)*

Today somebody else does the clicking. An AI agent such as Claude Code builds a small film in the Studio, and you keep the say in everything.

<p align="center">
  <a href="https://www.youtube.com/watch?v=9u4W0gJ2H4E"><img src="../images/tutorial-agent-video.jpg" width="640" alt="YouTube: An AI agent in your Studio"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=9u4W0gJ2H4E"><b>Watch the tutorial on YouTube</b></a> (2 minutes, in English), or follow it step by step below.</sub></p>

## What you need

- An AI agent that speaks MCP. I use Claude Code; Cursor, WorkBuddy and others work too.
- FLUX 3 Image Klein for the pictures, LTX-2.5 for the clips and Stable Audio for the music.
- About an hour. The agent and your card do the work, you answer now and then.

## 1. Connect it, just once

![Models → AI agents (MCP) with the line for Claude Code](../images/tutorial-agent-connect.jpg)

1. Open **Models → AI agents (MCP)**.
2. Click **Copy** next to *Claude Code*.
3. Paste the line into a terminal and press Enter.

That's the whole setup. From now on the agent finds NVAI-open by itself, as long as NVAI-open is running. For Cursor, WorkBuddy and others
there is an entry of their own right below. If your agent was already open, start it again.

## 2. Say what you want

![The first sentence in the terminal](../images/tutorial-agent-ask.jpg)

Write it the way you would tell somebody about it. This was mine:

> Please make me a short film about a snowman who would love to have a hat. About 15 seconds, like a 3D fairy tale, with gentle music, nobody
> speaks. Show me your plan first.

How long, which look, which sound: the more of that you say, the less it has to guess. And *Show me your plan first* is worth a lot, because
changing a plan costs nothing.

## 3. Read the plan

![The plan: three scenes, the music, the time it takes](../images/tutorial-agent-plan.jpg)

The agent first looks at your card and at the models you have. Then it writes down the scenes, the music and how long the computing will take.
Tell it what you don't like, or simply write *Yes, go*.

It's worth adding who chooses what. Mine was: *I'd like to choose the pictures, and you check the drafts yourself.*

## 4. Choose the pictures

![The window with the suggestions; none fits, with a note](../images/tutorial-agent-choose.jpg)

When there is something to choose, a window opens in NVAI-open. Click the picture you like and send your choice.

Nothing there yet? Tick **None fits, make it again** and write down why. In ours the hat was far too small, so I wrote *Please make it as big as
in shot 2*. A minute later there were new pictures, with a hat that fits.

## 5. Let it check

![A draft the agent threw away: a twig grows out of the snowman's head](../images/tutorial-agent-check.jpg)

The clips are computed on your own card. The agent looks at every draft before it goes on, and it is strict: in this first one, a twig grows out of
the snowman's head. It made the drafts of all three shots three times. When the hat still didn't move the way it should, it painted a picture
for the end of the shot as well, so that the movement has a goal. Even in a finished clip it found a second pom-pom and made that one again.

You can watch all of it in the Studio. Scenes, pictures and clips turn up there one after the other.

## 6. Carry on by yourself

![The finished film in the timeline](../images/tutorial-agent-timeline.jpg)

In the end you have a normal Studio project. Cut it, swap a clip, write another scene, or ask the agent for the next one. You can switch between
the two whenever you like.

## What the agent gets to see

NVAI-open computes on your PC. Claude Code itself runs on the internet: what you write to it and the pictures it checks go there, to Anthropic.
Pictures you don't want to share with anybody are better made without it.

If that part should stay at home as well, an AI on your own computer is possible too. [Strata](https://github.com/Niko1221/Strata), for example,
runs Qwen 4 locally and connects it to Claude Code and other agents. It then shares the graphics card with NVAI-open.

## Sentences that help

| You want | Write |
|---|---|
| to see first what is coming | *Show me your plan first.* |
| to choose yourself | *I'd like to choose the pictures.* |
| it to find mistakes by itself | *Check every draft yourself before you show it to me.* |
| the same character again | *Use the character card "Snowman".* |
| only one thing changed | *Keep everything, only make the hat bigger.* |
| to know how long it takes | *How long will that take on my card?* |

<details><summary>This film in numbers (RTX 5060 Ti, 16 GB)</summary>

| What | How many | Computing time |
|---|---|---|
| Pictures: characters, start and end images (FLUX 3 Image Klein) | 34 | 15 min |
| Drafts of the clips (LTX-2.5) | 12 | 21 min |
| Finished clips, 1920 × 1080, 5 s each | 4, three of them are in the film | 21 min |
| Music, 18 s each (Stable Audio 3) | 3 suggestions | 30 s |
| Export, YouTube 1080p | 1 | 13 s |

From my first sentence to the finished edit it took about 75 minutes, 58 of them were computing. The agent was Claude Code with Claude Sonnet.
It used the tools of NVAI-open 121 times, 51 of them to look at a picture or a clip.

</details>

## Go on from here

You have the ideas, and the agent does the clicking.

- [When a clip goes wrong](clip-goes-wrong.md): what to do when a draft isn't good
- [The timeline](timeline.md): cut the agent's film yourself
- [All tools and settings for agents](../CLAUDE_CODE.md)
- [All tutorials](README.md)
