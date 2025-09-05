KEYBINDS = {
    "closed-freeform": "q",
    "circle": "w",
    "rectangle": "e",
    "pan-and-zoom": "a",
    "slice-right": "ArrowRight",
    "slice-left": "ArrowLeft",
    "classes": [
        "1",
        "2",
        "3",
        "4",
        "5",
        "6",
        "7",
        "8",
        "9",
    ],
    "subvolumes": [
        # Due to the use of the shiftKey property, the value of 'key' is not reliable as would be the case with ctrlKey
        # Using value of 'code' instead
        "Digit1",
        "Digit2",
        "Digit3",
        "Digit4",
        "Digit5",
        "Digit6",
        "Digit7",
        "Digit8",
        "Digit9",
    ],
}

ANNOT_ICONS = {
    "closed-freeform": "fluent:draw-shape-20-filled",
    "circle": "gg:shape-circle",
    "rectangle": "gg:shape-square",
    "pan-and-zoom": "material-symbols:drag-pan-rounded",
    "slice-right": "line-md:arrow-right",
    "slice-left": "line-md:arrow-left",
    "jump-to-slice": "mdi:arrow",
    "export-annotation": "entypo:export",
    "no-more-slices": "pajamas:warning-solid",
    "export": "entypo:export",
    "submit": "formkit:submit",
    "parameters": "fluent-mdl2:machine-learning",
    "results": "entypo:download",
}

ANNOT_NOTIFICATION_MSGS = {
    "closed-freeform": "Closed freeform annotation mode",
    "circle": "Circle annotation mode",
    "rectangle": "Rectangle annotation mode",
    "pan-and-zoom": "Pan and zoom mode",
    "slice-right": "Next slice",
    "slice-left": "Previous slice",
    "slice-jump": "Jumped to slice",
    "export": "Annotation Exported!",
    "export-msg": "Succesfully exported in .json format.",
    "export-fail": "No Annotations to Export!",
    "export-fail-msg": "Please annotate an image before exporting.",
}

KEY_MODES = {
    KEYBINDS["closed-freeform"]: ("drawclosedpath", "closed-freeform"),
    KEYBINDS["circle"]: ("drawcircle", "circle"),
    KEYBINDS["rectangle"]: ("drawrect", "rectangle"),
    KEYBINDS["pan-and-zoom"]: ("pan", "pan-and-zoom"),
}
