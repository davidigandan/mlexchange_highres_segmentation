import dash_bootstrap_components as dbc
import dash_mantine_components as dmc
from dash import dcc, html
from dash_iconify import DashIconify


def get_subvolume_action_icon(type, subvolume_id, icon):
    """
    Returns the action icons needed for a subvolume item. Specifically, hide/show edit, and delete actions.
    """
    return dmc.ActionIcon(
        id={
            "type": type,
            "subvolume_id": subvolume_id,
        },
        variant="subtle",
        color="gray",
        children=DashIconify(icon=icon),
        size="lg",
    )

def get_subvolume_action_icon_2(type, subvolume_id, icon):
    """
    Returns the action icons needed for a subvolume item. Specifically, hide/show edit, and delete actions.
    """
    return dmc.ActionIcon(
        id={
            "type": type,
            "subvolume_id": subvolume_id,
        },
        variant="subtle",
        color="red",
        children=DashIconify(icon=icon),
        size="lg",
    )

def annotation_subvolume_item(subvolume_label, existing_subvolume_id, data=None):
    """
    Returns the layout for a subvolume item. Includes all relevant button and associated dcc.Stores
    that enable functionality with existing pattern-matching callbacks
    """
    if data:
        subvolume_label = data["label"]
        subvolume_id = data["subvolume_id"]
        subvolume_annotations = data["subvolume_annotations"]
        is_visible = data["is_visible"]
        subvolume_dims = 256
        box = {"x_start":data["x_start"], "x_end":data["x_end"], "y_start":data["y_start"], "y_end":data["y_end"], "top_slice":data["top_slice"], "bottom_slice":data["bottom_slice"]}

    else:
        subvolume_id = 0 if not existing_subvolume_id else max(existing_subvolume_id) + 1
        subvolume_annotations = {}
        is_visible = True
        subvolume_dims = 256
        box = None
    

    return html.Div(
        [ # This will store all the metadata for an individual subvolume
            dcc.Store(
                id={
                    "type": "annotation-subvolume-store",
                    "subvolume_id": subvolume_id
                },
                data={
                    "subvolume_label": subvolume_label,
                    "subvolume_id": subvolume_id,
                    "subvolume_annotations": subvolume_annotations,
                    "is_visible": is_visible,
                    "subvolume_dims": subvolume_dims,
                    "box": box,
                },
            ),
            # These stores are solely responsible for triggereing a callback when a subvolume is deleted or shown/hidden
            dcc.Store(
                id={"type": "deleted-subvolume-store", "subvolume_id": subvolume_id}
            ),
            dcc.Store(
                id={"type": "subvolume-visibility-store", "subvolume_id": subvolume_id},
                data={"is_visible": True},
            ),
            dcc.Store(
                id={"type": "edit-subvolume-store", "subvolume_id": subvolume_id},
                data=False,
            ),
            dcc.Store(
                id={"type": "arm-subvolume-placement-store", "subvolume_id": subvolume_id},
                data=False,
            ),

            html.Div(
                [
                    html.Div(
                        subvolume_label,
                        id={
                            "type": "annotation-subvolume-label",
                            "subvolume_id": subvolume_id,
                        },
                    ),
                ],
                style={"display": "flex", "justifyContent": "flex-row", "align-items": "center","color":"#9EA4AB"},
            ),
            html.Div(
                [
                    get_subvolume_action_icon("edit-annotation-subvolume", subvolume_id, "uil:edit"),
                    get_subvolume_action_icon("hide-annotation-subvolume", subvolume_id, "mdi:eye"),
                    get_subvolume_action_icon("delete-annotation-subvolume", subvolume_id, "octicon:trash-24"),
                    get_subvolume_action_icon_2("arm-annotation-subvolume-placement", subvolume_id, "mdi:target"),
                ],
                style={
                    "display": "flex",
                    "justifyContent": "flex-row",
                    "alignItems": "center",
                    "padding": "3px",
                },
            ),
            dmc.Modal(
                id={"type": "edit-annotation-subvolume-modal", "subvolume_id": subvolume_id},
                title="Edit a Custom Annotation Subvolume",
                children=[
                    html.Div(
                        [
                            html.Div(
                                [
                                    dmc.TextInput(
                                        id={
                                            "type": "edit-annotation-subvolume-text-input",
                                            "subvolume_id": subvolume_id,
                                        },
                                        placeholder="New subvolume label...",
                                    ),
                                ]
                            ),
                            html.Div(
                                id={"type": "bad-edit-label", "subvolume_id": subvolume_id},
                                style={"color": "red", "fontSize": "12px"},
                            ),                            
                        ],
                        style={
                            "display": "flex",
                            "justifyContent": "flex-row",
                            "alignItems": "center",
                        },                        
                    ),
                    # Button
                    html.Div(
                        [
                            dmc.Button(
                                id={
                                    "type": "save-edited-annotation-subvolume-btn",
                                    "subvolume_id": subvolume_id,
                                },
                                children="Save",
                            )
                        ],
                        style={
                            "display": "flex",
                            "justifyContent": "flex-end",
                        },                        
                    ),
                ],
            ),
            dmc.Modal(
                id={"type": "delete-annotation-subvolume-modal", "subvolume_id": subvolume_id},
                children=[
                    dmc.Center(
                        dmc.Text(
                            f"Are you sure you want to delete the annotation subvolume {subvolume_label} and all it's associated annotations?",
                            style={"marginBottom": 20},
                        ),
                    ),
                    dmc.Space(h=10),
                    html.Div(
                        [
                            dmc.Button(
                                id={
                                    "type": "modal-cancel-delete-subvolume-btn",
                                    "subvolume_id": subvolume_id,
                                },
                                children="Cancel",
                            ),
                            dmc.Space(w=10),
                            dmc.Button(
                                id={
                                    "type": "modal-continue-delete-subvolume-btn",
                                    "subvolume_id": subvolume_id,
                                },
                                children="Confirm",
                                variant="outline",
                                color="red",
                            ),
                        ],
                        style={
                            "display": "flex",
                            "justifyContent": "flex-end",
                        },
                    ),
                ],
            ),

            dmc.Modal(
                id={"type": "cannot-delete-last-subvolume-modal", "subvolume_id": subvolume_id},
                children=[
                    dmc.Center(
                        dmc.Text(
                            f"You cannot delete the last subvolume {subvolume_label}.",
                        ),
                    ),
                    dmc.Space(h=10),
                    html.Div(
                        [
                            dmc.Button(
                                id={
                                    "type": "ok-to-no-delete-last-subvolume-btn",
                                    "subvolume_id": subvolume_id,
                                },
                                children="Ok",
                            ),
                        ],
                        style={
                            "display": "flex",
                            "justifyContent": "flex-end",
                        },
                    ),
                ],
            ),
        ],
        style={
            "border": "1px solid #EAECEF",
            "borderRadius": "3px",
            "marginBottom": "4px",
            "display": "flex",
            "justifyContent": "space-between",
        },
        className="annotation-subvolume",
        id={"type": "annotation-subvolume", "subvolume_id": subvolume_id},
    )