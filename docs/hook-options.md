# Opening lines: three options for every video

`lib/hooks.py` checks and scores three opening lines that the agent writes with the script. It makes no model call.

A line is refused when it does not name the subject or make its point within 5 seconds, takes more than 8 seconds, cites no
dated fact, contains a number or superlative the cited fact does not state, warms up ("In this video", "大家好") or reads as clickbait.
Lines that pass get up to 100 points: how early the point is made (35), how early the subject is named (25), how solid the source
is (25) and whether it says something concrete (15). An opening type used in the last four videos costs 15 points. Rules, phrases and
points are in `config/topic-tutorial/hook_rules.yaml`, for English and Chinese.

The owner picks on the tap-to-approve page, together with the scene plan. `use_hook` puts the pick at the start of the script.

Limits: the score measures the rules, not how many people keep watching. Whether a cited fact really supports the wording stays the
agent's judgement. Times are estimates from the speaking pace; against the 18 recorded paragraphs of the El Niño video they were between
3 % short and 32 % long, 12 % long on average, so the check is slightly strict. The Chinese pace is the narrator's average and was not
compared line by line.

Tested on El Niño: the finished video names El Niño only after about 18 seconds, and the check says so.
