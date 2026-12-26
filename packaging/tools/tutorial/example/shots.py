"""What is recorded. Every function is one part and can be repeated alone: tutorial record <folder> text

    await b.open("Studio", project="…")       a fresh page with this tab and project
    await b.shot("name")                      a picture: shots/name.jpg
    await b.click("Export", name="export")    a real click on this text ("css=…" or a point (x, y) work too); the name
    await b.hover("Export", name="export")    remembers the place, clips.py sends the drawn pointer there: spot("export")
    await b.type("…", "type_{:03d}")          types, with a picture per letter; the same for scroll and drag
    await b.carry("css=…", "css=…", "over")   takes something out of the media panel and drops it on a track or into a box;
                                              c.carry in clips.py draws the tile at the pointer
    b.app("/api/…", {…})                      the REST interface of the copy, to prepare something nobody has to see
"""

FILM = "My first film"


async def _fresh(b):
    """An empty project in the recording copy, so every part starts the same way. Your own projects are not in there."""
    for p in b.app("/api/studio/projects"):
        if p["name"] == FILM:
            b.app(f"/api/studio/projects/{p['id']}", method="DELETE")
    b.app("/api/studio/projects", {"name": FILM})
    await b.open("Studio", project=FILM)


async def _menu(b):
    """Right click into the picture row, a little to the right of its name."""
    row = await b.find("Picture")
    await b.click((420, row[1]), name="row", right=True)


async def new_scene(b):
    await _fresh(b)
    await b.shot("start")
    await _menu(b)
    await b.shot("menu")
    await b.hover("New video scene here", name="new_scene")
    await b.shot("menu_hover")
    await b.click("New video scene here")
    await b.shot("scene")


async def text(b):
    await _fresh(b)
    await _menu(b)
    await b.click("New video scene here")
    await b.click("css=.st-side textarea", name="text")
    await b.type("A small red boat sails out of the harbour in the morning sun.", "type_{:03d}")
