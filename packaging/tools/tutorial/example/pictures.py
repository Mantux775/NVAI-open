"""Pictures for the written guide, from the same shots as the film: tutorial pictures <folder>"""
from composer import last_shot, spot
from doc_pictures import beside, cut, row

typed = "type_{:03d}".format(last_shot("type_{:03d}"))
row([cut("menu_hover", 0, 552, 700, 250, marks=[(1, *spot("row")), (2, *beside("new_scene"))]),
     cut(typed, 1270, 480, 330, 250, marks=[(3, *spot("text"))])], "new-scene.jpg")
