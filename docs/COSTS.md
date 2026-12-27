# What would it cost with others?

*Deutsch: [de/KOSTEN.md](de/KOSTEN.md)*

A 15-minute film costs about €4 of electricity with NVAI-open on your own graphics card, or about €15 on a rented one.
With the big online services the same amount of video costs about $100 to $800.

I wanted to know it myself, so I did the math. The prices come from the providers' own pages, as of 27 December 2026. The
computing times are measured.

<p align="center">
  <a href="https://www.youtube.com/watch?v=9743pyhYDO0"><img src="images/costs-video.jpg" width="640" alt="YouTube: what 15 minutes of AI film cost, online and at home"></a>
</p>
<p align="center"><sub><a href="https://www.youtube.com/watch?v=9743pyhYDO0"><b>Watch it on YouTube</b></a> (a good minute, in English), or read on.</sub></p>

## How I calculated

- The film is 15 minutes long. That's 900 seconds, or 180 clips of 5 seconds each.
- You rarely keep the first try. I count three tries per clip, so 540 clips in total. 540 × 5 seconds are 45 minutes of raw
  video, and a third of it ends up in the film.
- US prices with monthly billing, without tax. I count only the credits the film needs; a subscription bills the rest of
  the last month as well.

## The comparison

| Where | You pay for | Enough for | 15-minute film |
|---|---|---|---|
| **NVAI-open, your own RTX 5060 Ti**<br>LTX-2.5, 1080p | electricity | as much as you like | **about €4**<br>38 hours of computing |
| **NVAI-open, rented RTX 4080 SUPER**<br>LTX-2.5, 1080p | €0.64 per hour | 23 clips per hour | **about €15**<br>24 hours of computing |
| Google Flow<br>Omni Flash 1.2, 720p | AI Ultra, $100 a month | about 55 minutes a month | $100<br>one month |
| Runway<br>Gen-4.5 | Max, $95 a month | about 13 minutes a month | about $325<br>3.4 months |
| Higgsfield<br>Kling 4.0, 1080p | Ultra, $375 a month | about 37 minutes a month | about $450<br>1.2 months |
| Runway<br>Kling 4.0, 1080p | Max, $95 a month | about 7 minutes a month | about $635<br>6.7 months |
| Higgsfield<br>Seedance 2.5, 720p | Ultra, $375 a month | about 21 minutes a month | about $790<br>2.1 months |

"Enough for" means raw video; about a third of it ends up in your film. Start images, voices and music come on top
everywhere. With NVAI-open they cost only computing time.

## What a failed try costs

This is the biggest difference, and it's easy to miss. A 5-second clip that went wrong costs you

- less than a cent of electricity at home,
- about 3 cents on the rented card,
- 15 cents to $1.50 with the services above, every single time.

So here you can try until it fits.

**Faster with drafts:** choose "Draft" in the [project settings](STUDIO.md#project-settings). Then the three tries are quick
drafts, and only the one you keep is computed in full. That takes about 21 instead of 38 hours on an RTX 5060 Ti.

**Drafts at home, finish on a rented card:** the 540 drafts take about 10.5 hours on an RTX 5060 Ti and cost about €1 of
electricity. The rented RTX 4080 SUPER then finishes the 180 clips you keep in at most 8 hours, for at most €5. Together that's
about €6 instead of €15. The time the server is on without computing comes on top, for setting it up and loading the models. I
worked this out from the measured times and haven't tried it on a whole film yet. It goes with LTX-2.5; drafts from MiniMax H3
are finished on your own PC.

## What the others do better

- You don't need a graphics card there, and several clips compute at the same time. If you're in a hurry, that counts.
- Google is cheap for what you get. The video comes in 720p, and scaling clips of up to 10 seconds to 1080p costs nothing.
- Their models are strong. Try one of your own scenes in both before you decide.

## What to keep in mind here

- If you don't have a suitable graphics card yet, it costs money too, and a smaller one computes longer.
  [Which card runs which models](CARDS.md) · [Times](SETTINGS.md#video)
- For the electricity I assumed 300 watts for the whole computer and 35 cents per kilowatt hour, a common price in Germany.
- A rented server costs money even while nothing computes. Please read the
  [pitfalls and costs](tutorials/remote-gpu.md) first.
- Licenses: you may use LTX-2.5 for free below 10 million US dollars of annual revenue, and you label the film as made
  with AI. MiniMax H3 needs a license of its own in the EU, the UK, South Korea and the USA.
  [All models](MODELS.md)
- Your own time isn't in any of these numbers.

## Sources

- Google: [credits in Flow](https://support.google.com/flow/answer/16526234): Omni Flash 1.2 takes 3 credits per second in
  720p, AI Ultra for $100 has 10,000 credits a month.
- Runway: [plans and credits per model](https://runway.com/pricing): Max has 9,500 credits a month, Gen-4.5 takes 12 credits
  per second and Kling 4.0 in 1080p 23.5.
- Higgsfield: [plans](https://higgsfield.ai/pricing.md) with 9,000 credits a month for $375, and
  [credits per clip](https://higgsfield.ai/blog/how-much-does-ai-video-cost-2026) (prices of 30 October 2026): 10 seconds take
  40 credits with Kling 4.0 in 1080p and 70 with Seedance 2.5 in 720p.
- Not in the table: Kling's own subscription. I couldn't find an official number of credits for a Kling 4.0 clip.
- NVAI-open: LTX-2.5 at 1920 × 1088 in the best quality (DFR), 5 seconds with a start image: 250 seconds on an RTX 5060 Ti with
  16 GB, 157 seconds on an RTX 4080 SUPER with 32 GB.

Prices change often. If you find a wrong number, please tell me in an [issue](https://github.com/Mantux775/NVAI-open/issues).
No provider pays me for this.
