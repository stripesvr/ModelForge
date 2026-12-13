"""Realism pass: changes to tools defined elsewhere. Imported by schema_v7.py (patch runs after every module)."""


def _tool(tools, name):
    return next(t for t in tools if t["name"] == name)


def patch(tools):
    t = _tool(tools, "studio_shot")
    t["description"] = (
        "Take a presentable picture of the model in one call: a seamless backdrop, key, fill and rim lights sized to the "
        "subject, a camera that frames it with a margin in a picture shape that suits it, exposure set automatically, then a "
        "render. The default look=photo renders like a product photograph: Cycles (on the graphics card when there is one), "
        "a real studio environment that metal, glass and paint reflect, film-like AgX colour and a lens aperture that keeps "
        "the subject sharp while the backdrop softens. Use for every beauty shot and to show the user the result. Not for "
        "checking shape (use render_view or render_contact_sheet, which are neutral).")
    a = t["args"]
    a["look"] = {"type": "string", "enum": ["photo", "clean"], "default": "photo",
                 "description": "photo: photographic (Cycles, environment reflections, AgX, depth of field). clean: the "
                                "older flat studio look (EEVEE, grey world, Standard colour), faster."}
    a["environment"] = {"type": "string", "enum": ["studio", "courtyard", "forest", "city", "interior", "sunrise", "sunset", "night"],
                        "default": "studio",
                        "description": "With look=photo: the surroundings that light the model and show in its reflections "
                                       "(images that ship with Blender). With backdrop=false they are also the background."}
    a["depth_of_field"] = {"type": "boolean", "default": True,
                           "description": "With look=photo: focus on the subject with an aperture that keeps all of it sharp."}
    a["reflection_cards"] = {"type": "boolean", "default": True,
                             "description": "With look=photo: strip softboxes and black flags round the subject that only "
                                            "reflections see, so chrome, glass and gloss paint show crisp light and dark bands "
                                            "as in a product photograph. They do not light the model or appear in the picture."}
    a["engine"] = {"type": "string", "enum": ["eevee", "cycles"],
                   "description": "Default: cycles for look=photo, eevee for look=clean. eevee is fast; cycles is slower and more accurate."}
    t["returns"] = t["returns"].replace(", style, warning}", ", style, look, engine, warning}")

    v = _tool(tools, "create_vehicle")["args"]
    v["light_glow"]["default"] = 0.0
    v["light_glow"]["description"] = ("How strongly the head and tail lights glow. 0 (default): off, as in a daylight photograph, "
                                      "clear lenses over chrome reflectors. 2 to 4: switched on, for night scenes.")

    c = _tool(tools, "create_creature")
    c["description"] += (
        " Quadrupeds come with real fur (fur=true, the default): several hundred thousand hair strands grown over the skin, "
        "coloured from the coat and its markings, short on the face, legs and paws, longer on the body, a ruff on foxes and "
        "wolves and a full brush on a bushy tail, combed back along the body and down the legs, rendered with a hair shader. "
        "Eyes have a clear cornea over a flecked iris, so they catch real reflections. Look at fur with studio_shot "
        "(look=photo); the neutral render_view modes show the skin under it.")
    ca = c["args"]
    ca["fur"] = {"type": "boolean", "default": True,
                 "description": "Quadruped only: grow strand fur over the body (the realistic default). false: a bare "
                                "sculpted skin with painted coat, faster and lighter, for stylised or low-poly work."}
    ca["fur_length"] = {"type": "number", "minimum": 0.001,
                        "description": "Body fur length in meters. Default from the species (fox 4.5%, wolf 5%, dog 2.8%, "
                                       "cat 3%, bear 6% of the body length). Face, legs and paws are shorter in proportion."}
    ca["fur_density"] = {"type": "number", "minimum": 0.1, "maximum": 4.0, "default": 1.0,
                         "description": "Strand density relative to the default (1). 2 doubles the strand count; 0.5 halves it."}
    c["returns"] = c["returns"].replace(", note}", ", fur: {object, strands, length} when fur is grown, note}")

    h = _tool(tools, "create_character")
    h["args"]["max_tris"]["default"] = 40000
    h["args"]["max_tris"]["description"] = (h["args"]["max_tris"].get("description", "") + " Default 40000, enough to keep "
                                            "the face (jaw, cheekbones, nose, lips, eyelids); 3000 to 8000 for game characters.").strip()
    h["description"] += (" With realistic proportions (heads_tall 6.5 or more) the body is a real adult's (ribcage, shoulder "
                         "girdle, chest, arm and leg muscle masses joined smoothly like flesh, a relaxed bent elbow, hands with "
                         "fingers and thumb, a shirt that hangs from the chest, straight trouser legs, shaped shoes),"
                         " the head is built from its anatomy (jaw, chin, "
                         "cheekbones, brow ridge, nose), the eyes are life-size with a clear cornea under eyelids, the lips "
                         "are shaped, hair is real strands over the scalp, and the clothes end in clean hems and sit just "
                         "off the skin.")
    h["args"]["strand_hair"] = {"type": "boolean", "default": True,
                                "description": "With realistic proportions: grow real hair strands over the hair cap. false: "
                                               "the solid cap alone."}

    g = _tool(tools, "guide")["args"]["topic"]
    if "realism" not in g["enum"]:
        g["enum"].append("realism")
    mp = _tool(tools, "material_preset")["args"]
    mp["pristine"] = {"type": "boolean", "default": False,
                      "description": "false (default): the surface has the imperfections a real object has (gloss smudged "
                                     "in patches, fine scratches on metal and glossy paint, a little grime where surfaces "
                                     "meet). true: perfectly clean, for a brand-new showroom object."}
