"""What the film shows during each line of tutorial.json: one function per line.

All times follow the spoken words: line.at("choose") is the second at which the narrator says "choose". Speak a line again,
and the picture follows by itself. Calm is better than exciting: show the whole app, move the camera once, then let it rest.
"""
from composer import FULL, SAME, Black, Shot, Shots, spot

# The memory display at the top changes from picture to picture: take it from one picture for all of them
SAME.append((("",), "start", (1050, 0, 140, 50)))


def line_1(line):
    c = line.clip(rest=0.3)
    c.show(0, Shot("start"))
    return c


def line_2(line):
    c = line.clip()
    row, choose = line.at("right"), line.at("choose")
    c.show(0, Shot("start")).show(row + 0.05, Shot("menu"))
    c.show(choose, Shot("menu_hover")).show(choose + 0.55, Shot("scene"))
    c.pointer(0.2, 800, 420).pointer(row, *spot("row"), click=True)
    c.pointer(row + 0.4, *spot("row")).pointer(choose + 0.5, *spot("new_scene"), click=True)
    return c


def line_3(line):
    c = line.clip(rest=0.8)
    write = line.at("write")
    c.show(0, Shot("type_000")).show(write + 0.2, Shots("type_{:03d}", 0, None, fps=30))
    c.camera(0.1, *FULL).camera(1.5, 1040, 380, 1.25)    # one slow move, the rest of the app stays in sight
    c.pointer(0, *spot("new_scene")).pointer(write, *spot("text"), click=True)
    return c


def line_4(line):
    c = line.clip(rest=2.5, voice=0.5)
    c.show(0, Black())                                   # the link from tutorial.json fades in here
    return c
