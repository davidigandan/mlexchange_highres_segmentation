import json
import os
import random
import re
import time
import uuid

import dash_mantine_components as dmc
import plotly.express as px
from dash import (
    ALL,
    MATCH,
    ClientsideFunction,
    Input,
    Output,
    Patch,
    State,
    callback,
    clientside_callback,
    ctx,
    dcc,
    html,
    no_update,
)
from dash.exceptions import PreventUpdate
from dash_iconify import DashIconify

from components.annotation_class import annotation_class_item
from components.annotation_subvolume import annotation_subvolume_item
from components.parameter_items import ParameterItems
from constants import ANNOT_ICONS, ANNOT_NOTIFICATION_MSGS, KEY_MODES, KEYBINDS
from utils.annotations import Annotations
from utils.data_utils import models, tiled_datasets, tiled_masks
from utils.plot_utils import generate_notification, generate_notification_bg_icon_col

# TODO - temporary local file path and user for annotation saving and exporting
EXPORT_FILE_PATH = os.getenv("EXPORT_FILE_PATH", "exported_annotation_data.json")
USER_NAME = os.getenv("USER_NAME", "user1")

# Create an empty file if it doesn't exist
if not os.path.exists(EXPORT_FILE_PATH):
    open(EXPORT_FILE_PATH, "w").close()

@callback(
    Output("current-mode", "data"),
    Output("mode-selector-switch", "styles"),
    Output("model-info-img", "src"),
    Output("reference", "href"),
    Input("mode-selector-switch", "checked"),
)
def update_mode(checked):
    mode = "normal" if checked else "Volseg"
    styles = {
        "track": {
            "backgroundColor": "rgb(34, 139, 230)" if checked else "rgb(255, 215, 0)",  # gold-yellow
        }
    }
    image= "/assets/dlsia.png" if checked else "/assets/volseg.png"
    link= "https://dlsia.readthedocs.io/en/latest/" if checked else "https://confluence.diamond.ac.uk/display/DIAD/Volume+Segmantics+User+Guide"
    return mode, styles,image,link

@callback(
    Output("model-list", "data"),
    Output("model-list", "value"),
    Input("current-mode", "data"),
)
def update_model_list(mode):
    print("f[INFO]Current mode: ", mode)
    options = models.models_by_mode.get(mode,[])
    select_data = [{"label":m, "value":m} for m in options]
    default_value = options[0] if options else None
    return select_data, default_value

@callback(
    Output("subvolume-panel", "style"),
    Input("current-mode", "data"),
)
def toggle_subvolume_panel(mode):
    if mode == "Volseg":
        return {"display": "block"}
    return {"display": "none"}

@callback(
    Output("generate-annotation-subvolume-modal", "opened"),
    Output("create-annotation-subvolume", "disabled"),
    Output("bad-subvolume-label", "children"),
    Input("generate-annotation-subvolume", "n_clicks"), # the add new subvolume button
    Input("create-annotation-subvolume", "n_clicks"), # save new subvolume
    Input("annotation-subvolume-label", "value"), # listen for typing changes
    State("generate-annotation-subvolume-modal", "opened"),
    State({"type": "annotation-subvolume-store", "subvolume_id": ALL}, "data"),
    prevent_initial_call=True,
)
def open_annotation_subvolume_modal(
        generate, create, new_subvolume_label, opened, all_annotation_subvolume_store
):
    """
    This callback opens and closed the modal that is used to create a new annotation subvolume and checks if the subvolume name  is available
    """
    current_subvolumes = [a["subvolume_label"] for a in all_annotation_subvolume_store]
    if ctx.triggered_id in ["annotation-subvolume-label"]:
        disable_subvolume_creation = False
        error_msg = []
        if new_subvolume_label in current_subvolumes:
            disable_subvolume_creation = True
            error_msg.append("Subvolume with this label already exists.")
            error_msg.append(html.Br())
        if new_subvolume_label == "":
            disable_subvolume_creation = True
            error_msg.append("Subvolume label cannot be empty.")
            error_msg.append(html.Br())
        if new_subvolume_label == "Unlabeled":
            disable_subvolume_creation = True
            error_msg.append("Subvolume label cannot be 'Unlabeled'.")
            error_msg.append(html.Br())
        return no_update, disable_subvolume_creation, error_msg
    return not opened, False, ""

@callback(
    Output("annotation-subvolume-label", "value"),
    Output("annotation-subvolume-container", "children", allow_duplicate=True),
    # Output("current-subvolume-selection", "data"),
    Output("notifications-container", "children", allow_duplicate=True),
    Input("create-annotation-subvolume", "n_clicks"),
    State("annotation-subvolume-container", "children"),
    State("annotation-subvolume-label", "value"),
    State({"type": "annotation-subvolume-store", "subvolume_id": ALL}, "data"),
    prevent_initial_call=True,
)
def add_annotation_subvolume(
        create, current_subvolumes, new_subvolume_label, all_subvolumes_data
):
    """
    This callback adds a new annotation subvolume with the same chosen label, and creates notification
    """
    existing_ids = [annotation["subvolume_id"] for annotation in all_subvolumes_data]
    current_subvolumes.append(
        annotation_subvolume_item(new_subvolume_label, existing_ids)
    )
    
    
    notification = generate_notification_bg_icon_col(
        f"New subvolume '{new_subvolume_label}' created", "green", "mdi:check"
    )
    # TO-DO: Fix this
    # return "", current_subvolumes, new_subvolume_label, notification
    return "", current_subvolumes, notification

@callback(
    Output("current-subvolume-selection", "data", allow_duplicate=True),
    Output("notifications-container", "children", allow_duplicate=True),
    Input({"type": "annotation-subvolume", "subvolume_id": ALL}, "n_clicks"), 
    Input("keybind-event-listener", "event"), 
    State({"type": "annotation-subvolume-store", "subvolume_id": ALL}, "data"), 
    State("generate-annotation-subvolume-modal", "opened"), 
    State({"type": "edit-annotation-subvolume-modal", "subvolume_id": ALL}, "opened"), 
    State("current-subvolume-selection", "data"), 
    State("control-accordion", "value"), 
    State("generate-annotation-class-modal", "opened"),
    State({"type": "edit-annotation-class-modal", "index": ALL}, "opened"),
    prevent_initial_call=True,
)
def update_current_subvolume_selection(
    subvolume_selected, 
    keybind_event_listener,
    all_annotation_subvolumes,
    generate_subvolume_modal_opened,
    edit_subvolume_modal_opened, 
    previous_current_selection, 
    control_accordion_state, 
    generate_class_modal_opened, 
    edit_class_modal_opened, 
):
    """
    This callback is responsible for updating the current subvolume selection when a subvolume is clicked or keybind is pressed
    """

    current_selection = None
    label_name = None
    if ctx.triggered_id == "keybind-event-listener":
        # user is going to type in the class and subvolume creation/edit modals and we don't want to trigger this callback using keys
        if generate_subvolume_modal_opened or generate_class_modal_opened or any(edit_subvolume_modal_opened or []) or any(edit_class_modal_opened or []):
            raise PreventUpdate
        if (
            control_accordion_state is not None
            and "run-model" in control_accordion_state
        ):
            raise PreventUpdate
        pressed_key = (
            keybind_event_listener.get("code", None) if keybind_event_listener and (keybind_event_listener.get("shiftKey", None)) else None
        )
        if not pressed_key:
            raise PreventUpdate
        # if key pressed is not a valid keybind for subvolume creation
        if pressed_key not in KEYBINDS["subvolumes"]:
            raise PreventUpdate
        selected_label_idx = KEYBINDS["subvolumes"].index(pressed_key)

        # if the key pressed corresponds to a subvolume that doesn't exist
        if selected_label_idx >= len(all_annotation_subvolumes):
            raise PreventUpdate
        
        
        label_name = all_annotation_subvolumes[selected_label_idx]["subvolume_label"]
        current_selection = all_annotation_subvolumes[selected_label_idx]["subvolume_id"]
        notification = generate_notification_bg_icon_col(
            f"{label_name} subvolume selected", "blue", "mdi:color"
        )
    else:
        if ctx.triggered_id:
            if len(ctx.triggered) == 1:
                for s in all_annotation_subvolumes:
                    if s["subvolume_id"] == ctx.triggered_id["subvolume_id"]:
                        current_selection = s["subvolume_id"]
            # More than one item in the trigger means the trigger comes from adding/deleting a new subvolume
            # make the last one in the UI the selected subvolume
            elif len(all_annotation_subvolumes) > 0:
                current_selection = all_annotation_subvolumes[-1]["subvolume_id"]
        notification = no_update

    # if the key pressed corresponds to the currently selected subvolume, do nothing
    if previous_current_selection == current_selection:
        raise PreventUpdate
    return current_selection, notification

@callback(
    Output({"type": "annotation-subvolume", "subvolume_id": ALL}, "style"),
    Input("current-subvolume-selection", "data"),
    State({"type": "annotation-subvolume-store", "subvolume_id": ALL}, "data"),
)
def update_selected_subvolume_style(selected_subvolume, all_annotation_subvolumes):
    """
    This callback is responsible for updating the style of the selected annotation subvolume to make it appear
    like it has been "selected"
    """
    default_style = {
        "border": "1px solid #EAECEF",
        "borderRadius": "3px",
        "marginBottom": "4px",
        "display": "flex",
        "justifyContent": "space-between",
    }
    selected_style = {
        "border": "1px solid #EAECEF",
        "borderRadius": "3px",
        "marginBottom": "4px",
        "display": "flex",
        "justifyContent": "space-between",
        "backgroundColor": "#EAECEF",
    }
    ids = [s["subvolume_id"] for s in all_annotation_subvolumes]
    if selected_subvolume in ids:
        # find index of selected subvolume and change its style
        index = ids.index(selected_subvolume)
        styles = [default_style] * len(ids)
        styles[index] = selected_style
        return styles
    else:
        # set last class to selected style
        styles = [default_style] * len(ids)
        styles[-1] = selected_style
        return styles

@callback(
    Output({"type": "edit-annotation-subvolume-modal", "subvolume_id": MATCH}, "opened"),
    Output({"type": "save-edited-annotation-subvolume-btn", "subvolume_id": MATCH}, "disabled"),
    Output({"type": "bad-edit-label", "subvolume_id": MATCH}, "children"),
    Output({"type": "edit-annotation-subvolume-modal", "subvolume_id": MATCH}, "title"),
    Output(
        {"type": "edit-annotation-subvolume-text-input", "subvolume_id": MATCH},
        "value",
        allow_duplicate=True,
    ),
    Input({"type": "edit-annotation-subvolume", "subvolume_id": MATCH}, "n_clicks"), # the edit button
    Input({"type": "save-edited-annotation-subvolume-btn", "subvolume_id": MATCH}, "n_clicks"), # save edited subvolume
    Input({"type": "edit-annotation-subvolume-text-input", "subvolume_id": MATCH}, "value"), # listen for typing changes
    State({"type": "edit-annotation-subvolume-modal", "subvolume_id": MATCH}, "opened"),
    State({"type": "annotation-subvolume-store", "subvolume_id": MATCH}, "data"),
    State({"type": "annotation-subvolume-store", "subvolume_id": ALL}, "data"),
    prevent_initial_call=True,
)
def open_edit_subvolume_modal(
    edit_button,
    edit_modal,
    new_label,
    opened,
    subvolume_to_edit,
    all_annotation_subvolume_store,
):
    print("Callback fired: ")
    """This callback opens and closed the modal that is used to edit an existing annotation subvolume and checks if the subvolume name  is available"""
    modal_title = f"Edit subvolume '{subvolume_to_edit['subvolume_label']}'"
    # add the current subvolume name in the modal (in case user wants to only edit on thing)
    if ctx.triggered_id["type"] == "edit-annotation-subvolume":
        return (
            not opened,
            no_update,
            no_update,
            no_update,
            subvolume_to_edit["subvolume_label"],
        )
    # check for duplicate subvolume label
    if ctx.triggered_id["type"] in ["edit-annotation-subvolume-text-input"]:
        # get all labels
        current_subvolumes = [a["subvolume_label"] for a in all_annotation_subvolume_store]
        # its okay to rename the current subvolume to its current name
        current_subvolumes.remove(subvolume_to_edit["subvolume_label"])
        edit_disabled = False
        error_msg = []
        if new_label in current_subvolumes:
            error_msg.append(html.Br())
            error_msg.append("Subvolume with this label already exists.")
            error_msg.append(html.Br())
            edit_disabled = True
        if new_label == "":
            error_msg.append("Subvolume label cannot be empty.")
            error_msg.append(html.Br())
            edit_disabled = True
        if new_label == "Unlabeled":
            error_msg.append("Subvolume label cannot be 'Unlabeled'.")
            error_msg.append(html.Br())
            edit_disabled = True
        return no_update, edit_disabled, error_msg, modal_title, no_update
    return not opened, False, no_update, modal_title, no_update


@callback(
    Output({"type": "annotation-subvolume-label", "subvolume_id": MATCH}, "children"),
    Output({"type": "annotation-subvolume-store", "subvolume_id": MATCH}, "data"),
    Output({"type": "annotation-subvolume", "subvolume_id": MATCH}, "n_clicks"),
    Output({"type": "edit-subvolume-store", "subvolume_id": MATCH}, "data"),
    Output({"type": "edit-annotation-subvolume-modal", "subvolume_id": MATCH}, "opened", allow_duplicate=True),
    Input({"type": "save-edited-annotation-subvolume-btn", "subvolume_id": MATCH}, "n_clicks"),
    State({"type": "edit-annotation-subvolume-text-input", "subvolume_id": MATCH}, "value"),
    State({"type": "annotation-subvolume-store", "subvolume_id": MATCH}, "data"),
    prevent_initial_call=True,
)
def edit_annotation_subvolume(edit_clicked, new_label, annotation_subvolume_store):
    """
    This callback edits the name of an annotation subvolume by updating subvolume-store metadata.
    We also trigger edit-subvolume-store so we can then redraw if needed.
    """
    # update store meta data
    annotation_subvolume_store["subvolume_label"] = new_label
    
    # Close the modal and trigger the edit store
    return new_label, annotation_subvolume_store, 1, True, False


@callback(
    Output({"type": "delete-annotation-subvolume-modal", "subvolume_id": MATCH}, "opened"),
    Output({"type": "delete-annotation-subvolume-modal", "subvolume_id": MATCH}, "title"),
    Output({"type": "cannot-delete-last-subvolume-modal", "subvolume_id": MATCH}, "opened"),
    Input({"type": "delete-annotation-subvolume", "subvolume_id": MATCH}, "n_clicks"),
    Input({"type": "modal-continue-delete-subvolume-btn", "subvolume_id": MATCH}, "n_clicks"),
    Input({"type": "modal-cancel-delete-subvolume-btn", "subvolume_id": MATCH}, "n_clicks"),
    Input({"type": "ok-to-no-delete-last-subvolume-btn", "subvolume_id": MATCH}, "n_clicks"),
    State({"type": "cannot-delete-last-subvolume-modal", "subvolume_id": MATCH}, "opened"),
    State({"type": "delete-annotation-subvolume-modal", "subvolume_id": MATCH}, "opened"),
    State({"type": "annotation-subvolume-store", "subvolume_id": MATCH}, "data"),
    State({"type": "annotation-subvolume-store", "subvolume_id": ALL}, "data"),
    prevent_initial_call=True,
)
def open_delete_subvolume_modal(
    remove_subvolume,
    continue_remove_subvolume_modal,
    cancel_remove_subvolume_modal,
    ok_not_delete_modal,
    cannot_delete_modal_opened,
    delete_modal_opened,
    subvolume_to_delete,
    all_annotation_subvolumes,
):
    """
    This callback opens and closes the modal that allows you to delete an existing annotation subvolume
    and triggers the delete_annotation_subvolume() callback. It prevents the user from deleting the last subvolume.
    """
    if len(all_annotation_subvolumes) == 1:
        return no_update, no_update, not cannot_delete_modal_opened
    modal_title = f"Delete subvolume: {subvolume_to_delete['subvolume_label']}"
    return not delete_modal_opened, modal_title, no_update


@callback(
    Output({"type": "deleted-subvolume-store", "subvolume_id": MATCH}, "data"),
    Input({"type": "modal-continue-delete-subvolume-btn", "subvolume_id": MATCH}, "n_clicks"),
    State({"type": "annotation-subvolume-store", "subvolume_id": MATCH}, "data"),
    prevent_initial_call=True,
)
def clear_annotation_subvolume(
    remove,
    annotation_subvolume_store,
):
    """This callback updates the deleted-subvolume-store with the id of the subvolume to delete"""
    deleted_subvolume = annotation_subvolume_store["subvolume_id"]
    return deleted_subvolume


@callback(
    Output("annotation-subvolume-container", "children"),
    Input({"type": "deleted-subvolume-store", "subvolume_id": ALL}, "data"),
    State("annotation-subvolume-container", "children"),
    prevent_initial_call=True,
)
def delete_annotation_subvolume(is_deleted, all_subvolumes):
    """This callback deletes the subvolume from memory using the id from the deleted-subvolume-store"""
    is_deleted = [x for x in is_deleted if x is not None]
    if is_deleted:
        is_deleted = is_deleted[0]
        updated_subvolumes = [
            s for s in all_subvolumes if s["props"]["id"]["subvolume_id"] != is_deleted
        ]
        return updated_subvolumes
    return no_update


@callback(
    Output(
        {"type": "annotation-subvolume-store", "subvolume_id": MATCH}, "data", allow_duplicate=True
    ),
    Output({"type": "subvolume-visibility-store", "subvolume_id": MATCH}, "data"),
    Output({"type": "hide-annotation-subvolume", "subvolume_id": MATCH}, "children"),
    Input({"type": "hide-annotation-subvolume", "subvolume_id": MATCH}, "n_clicks"),
    State({"type": "annotation-subvolume-store", "subvolume_id": MATCH}, "data"),
    State({"type": "subvolume-visibility-store", "subvolume_id": MATCH}, "data"),
    prevent_initial_call=True,
)
def hide_show_annotation_subvolume(
    hide_show_click,
    annotation_subvolume_store,
    subvolume_visibility_store,
):
    """
    This callback updates both the annotation-subvolume-store (which contains the subvolume data)
    and the subvolume-visibility-store which is used to trigger any callbacks that need to
    respond to visibility changes. Also updates the hide/show icon accordingly.
    """
    is_visible = annotation_subvolume_store["is_visible"]
    annotation_subvolume_store["is_visible"] = not is_visible
    subvolume_visibility_store["is_visible"] = not is_visible
    if is_visible:
        updated_icon = DashIconify(icon="mdi:hide")
    else:
        updated_icon = DashIconify(icon="mdi:eye")
    return annotation_subvolume_store, subvolume_visibility_store, updated_icon


@callback(
    Output({"type": "arm-subvolume-placement-store", "subvolume_id": ALL}, "data"),
    Output({"type": "arm-annotation-subvolume-placement", "subvolume_id": ALL}, "color"),
    Input({"type": "arm-annotation-subvolume-placement", "subvolume_id": ALL}, "n_clicks"),
    State({"type": "arm-subvolume-placement-store", "subvolume_id": ALL}, "data"),
    State({"type": "annotation-subvolume-store", "subvolume_id": ALL}, "data"),
    prevent_initial_call=True,
)
def arm_subvolume_placement(arm_button_clicks, current_armed_states, all_subvolume_stores):
    """
    This callback manages the armed state for subvolume placement. Only one subvolume can be armed at a time.
    When a subvolume is armed, all others are automatically disarmed. Target icon is green when armed, red when disarmed.
    """
    # Find which button was clicked
    triggered_id = ctx.triggered_id
    if not triggered_id:
        raise PreventUpdate
    
    clicked_subvolume_id = triggered_id["subvolume_id"]
    print(f"Arming subvolume placement for subvolume_id: {clicked_subvolume_id}")
    
    # Create new armed states and colors - only the clicked subvolume should be armed
    new_armed_states = []
    new_colors = []
    
    for i, subvolume_store in enumerate(all_subvolume_stores):
        if subvolume_store["subvolume_id"] == clicked_subvolume_id:
            # Toggle the clicked subvolume's armed state
            current_state = current_armed_states[i] if i < len(current_armed_states) else False
            new_state = not current_state
            new_armed_states.append(new_state)
            # Green when armed, red when disarmed
            new_colors.append("green" if new_state else "red")
            print(f"Subvolume {clicked_subvolume_id} armed state: {current_state} -> {new_state}, color: {'green' if new_state else 'red'}")
        else:
            # Disarm all other subvolumes
            new_armed_states.append(False)
            new_colors.append("red")  # All disarmed subvolumes are red
    
    return new_armed_states, new_colors


@callback(
    Output({"type": "annotation-subvolume-store", "subvolume_id": ALL}, "data", allow_duplicate=True),
    Output({"type": "arm-subvolume-placement-store", "subvolume_id": ALL}, "data", allow_duplicate=True),
    Input("image-viewer", "clickData"),
    State({"type": "arm-subvolume-placement-store", "subvolume_id": ALL}, "data"),
    State({"type": "annotation-subvolume-store", "subvolume_id": ALL}, "data"),
    State("image-selection-slider", "value"),
    prevent_initial_call=True,
)
def place_subvolume_on_click(
    click_data,
    all_armed_states,
    all_subvolume_stores,
    current_slice,
):
    """
    This callback listens for clicks on the image viewer and places a subvolume if any subvolume
    is armed for placement. It calculates the box coordinates from the click center point.
    """
    print("=== place_subvolume_on_click callback triggered ===")
    print(f"Click data: {click_data}")
    print(f"Armed states: {all_armed_states}")
    print(f"Current slice: {current_slice}")
    print(f"Number of subvolume stores: {len(all_subvolume_stores) if all_subvolume_stores else 0}")
    
    if not click_data:
        print("No click data - preventing update")
        raise PreventUpdate
        
    if not any(all_armed_states):
        print("No armed subvolumes - preventing update")
        raise PreventUpdate
    
    # Find which subvolume is armed for placement
    armed_index = None
    for i, armed in enumerate(all_armed_states):
        if armed:
            armed_index = i
            print(f"Found armed subvolume at index {i}")
            break
    
    if armed_index is None:
        print("Armed index is None - preventing update")
        raise PreventUpdate
    
    # Get click coordinates
    click_x = click_data['points'][0]['x']
    click_y = click_data['points'][0]['y']
    print(f"Click coordinates: x={click_x}, y={click_y}")
    
    # Subvolume dimensions (should match the value in annotation_subvolume.py)
    subvolume_dims = 256
    half_dims = subvolume_dims // 2
    print(f"Subvolume dimensions: {subvolume_dims}, half_dims: {half_dims}")
    
    # Calculate box boundaries with click as center
    x_start = max(0, int(click_x - half_dims))
    x_end = int(click_x + half_dims)
    y_start = max(0, int(click_y - half_dims))
    y_end = int(click_y + half_dims)
    print(f"Calculated box boundaries: x_start={x_start}, x_end={x_end}, y_start={y_start}, y_end={y_end}")
    
    # Calculate slice boundaries
    top_slice = current_slice - 1  # Convert to 0-based indexing
    bottom_slice = top_slice + subvolume_dims
    print(f"Slice boundaries: top_slice={top_slice}, bottom_slice={bottom_slice}")
    
    # Create the box dictionary
    box = {
        "x_start": x_start,
        "x_end": x_end,
        "y_start": y_start,
        "y_end": y_end,
        "top_slice": top_slice,
        "bottom_slice": bottom_slice
    }
    print(f"Created box: {box}")
    
    # Get the armed subvolume info
    armed_subvolume = all_subvolume_stores[armed_index]
    print(f"Armed subvolume: {armed_subvolume['subvolume_label']} (ID: {armed_subvolume['subvolume_id']})")
    
    # Update the armed subvolume store with the new box
    updated_subvolume_stores = []
    updated_armed_states = []
    
    for i, (subvolume_store, armed) in enumerate(zip(all_subvolume_stores, all_armed_states)):
        if i == armed_index:
            # Update the armed subvolume with the new box
            updated_store = subvolume_store.copy()
            updated_store["box"] = box
            updated_subvolume_stores.append(updated_store)
            # Disarm this subvolume
            updated_armed_states.append(False)
            print(f"Updated subvolume {subvolume_store['subvolume_label']} with new box and disarmed")
        else:
            # Keep other subvolumes unchanged
            updated_subvolume_stores.append(subvolume_store)
            updated_armed_states.append(armed)
    
    print(f"Final armed states: {updated_armed_states}")
    print("=== place_subvolume_on_click callback completed ===")
    
    return updated_subvolume_stores, updated_armed_states


@callback(
    Output("current-class-selection", "data", allow_duplicate=True),
    Output("notifications-container", "children", allow_duplicate=True),
    Input({"type": "annotation-class", "index": ALL}, "n_clicks"),
    Input("keybind-event-listener", "event"),
    State({"type": "annotation-class-store", "index": ALL}, "data"),
    State("generate-annotation-class-modal", "opened"),
    State({"type": "edit-annotation-class-modal", "index": ALL}, "opened"),
    State("current-class-selection", "data"),
    State("control-accordion", "value"),
    State("generate-annotation-subvolume-modal", "opened"), 
    State({"type": "edit-annotation-subvolume-modal", "subvolume_id": ALL}, "opened"),
    prevent_initial_call=True,
)
def update_current_class_selection(
    class_selected,
    keybind_event_listener,
    all_annotation_classes,
    generate_class_modal_opened,
    edit_class_modal_opened,
    previous_current_selection,
    control_accordion_state,
    generate_annotation_modal_opened,
    edit_annotation_modal_opened,
):
    """
    This callback is responsible for updating the current class selection when a class is clicked on,
    or when a keybind is pressed.
    """
    current_selection = None
    label_name = None
    if ctx.triggered_id == "keybind-event-listener":
        # user is going to type in the class and subvolume creation/edit modals and we don't want to trigger this callback using keys
        if generate_class_modal_opened or generate_annotation_modal_opened or any(edit_class_modal_opened or []) or any(edit_annotation_modal_opened or []):
            raise PreventUpdate
        if (
            control_accordion_state is not None
            and "run-model" in control_accordion_state
        ):
            raise PreventUpdate
        pressed_key = (
            keybind_event_listener.get("key", None) if keybind_event_listener and (keybind_event_listener.get("ctrlKey", None) or keybind_event_listener.get("metaKey", None)) else None
        )
        if not pressed_key:
            raise PreventUpdate
        # if key pressed is not a valid keybind for class selection
        if pressed_key not in KEYBINDS["classes"]:
            raise PreventUpdate
        selected_color_idx = KEYBINDS["classes"].index(pressed_key)

        # if the key pressed corresponds to a class that doesn't exist
        if selected_color_idx >= len(all_annotation_classes):
            raise PreventUpdate

        current_selection = all_annotation_classes[selected_color_idx]["color"]
        label_name = all_annotation_classes[selected_color_idx]["label"]
        notification = generate_notification_bg_icon_col(
            f"{label_name} class selected", current_selection, "mdi:color"
        )
    else:
        if ctx.triggered_id:
            if len(ctx.triggered) == 1:
                for c in all_annotation_classes:
                    if c["class_id"] == ctx.triggered_id["index"]:
                        current_selection = c["color"]
            # More than one item in the trigger means the trigger comes from adding/deleting a new class
            # make the selected class the last one in the UI
            elif len(all_annotation_classes) > 0:
                current_selection = all_annotation_classes[-1]["color"]
        notification = no_update

    # if the key pressed corresponds to the currently selected class, do nothing
    if previous_current_selection == current_selection:
        raise PreventUpdate

    return current_selection, notification


@callback(
    Output({"type": "annotation-class", "index": ALL}, "style"),
    Input("current-class-selection", "data"),
    State({"type": "annotation-class-store", "index": ALL}, "data"),
)
def update_selected_class_style(selected_class, all_annotation_classes):
    """
    This callback is responsible for updating the style of the selected annotation class to make it appear
    like it has been "selected"
    """
    default_style = {
        "border": "1px solid #EAECEF",
        "borderRadius": "3px",
        "marginBottom": "4px",
        "display": "flex",
        "justifyContent": "space-between",
    }
    selected_style = {
        "border": "1px solid #EAECEF",
        "borderRadius": "3px",
        "marginBottom": "4px",
        "display": "flex",
        "justifyContent": "space-between",
        "backgroundColor": "#EAECEF",
    }
    ids = [c["color"] for c in all_annotation_classes]
    if selected_class in ids:
        # find index of selected class and change its style
        index = ids.index(selected_class)
        styles = [default_style] * len(ids)
        styles[index] = selected_style
        return styles
    else:
        # set last class to selected style
        styles = [default_style] * len(ids)
        styles[-1] = selected_style
        return styles


@callback(
    Output("image-viewer", "figure", allow_duplicate=True),
    Output("closed-freeform", "style"),
    Output("circle", "style"),
    Output("rectangle", "style"),
    Output("pan-and-zoom", "style"),
    Output("annotation-store", "data", allow_duplicate=True),
    Output("notifications-container", "children", allow_duplicate=True),
    Input("closed-freeform", "n_clicks"),
    Input("circle", "n_clicks"),
    Input("rectangle", "n_clicks"),
    Input("pan-and-zoom", "n_clicks"),
    Input("keybind-event-listener", "event"),
    Input({"type": "arm-subvolume-placement-store", "subvolume_id": ALL}, "data"),
    State("annotation-store", "data"),
    State("generate-annotation-class-modal", "opened"),
    State({"type": "edit-annotation-class-modal", "index": ALL}, "opened"),
    State("control-accordion", "value"),
    State("image-viewer", "figure"),
    State("generate-annotation-subvolume-modal", "opened"), 
    State({"type": "edit-annotation-subvolume-modal", "subvolume_id": ALL}, "opened"),
    prevent_initial_call=True,
)
def annotation_mode(
    closed,
    circle,
    rect,
    pan_and_zoom,
    keybind_event_listener,
    subvolume_armed_states,
    annotation_store,
    generate_class_modal_opened,
    edit_class_modal_opened,
    control_accordion_state,
    fig,
    generate_subvolume_modal_opened,
    edit_subvolume_modal_opened,
    
):
    """
    This callback is responsible for changing the annotation mode and the style of the buttons.
    It also accepts keybinds to change the annotation mode.
    """

    # Check if any subvolume placement is armed
    is_placement_armed = any(subvolume_armed_states) if subvolume_armed_states else False
    print(f"annotation_mode: is_placement_armed = {is_placement_armed}")
    
    # If subvolume placement is armed, override the mode to rectangle and set dragmode to "subvolume-placement"
    if is_placement_armed:
        print("Subvolume placement is armed - forcing rectangle mode")
        patched_figure = Patch()
        patched_figure["layout"]["dragmode"] = "drawrect"
        annotation_store["dragmode"] = "subvolume-placement"
        
        # Set all buttons to inactive except rectangle
        active = {"backgroundColor": "#EAECEF"}
        inactive = {"border": "1px solid white"}
        styles = {
            "closed-freeform": inactive,
            "circle": inactive,
            "rectangle": active,  # Rectangle is active for subvolume placement
            "pan-and-zoom": inactive,
        }
        
        notification = generate_notification(
            "Subvolume placement mode active - draw rectangle to place subvolume", 
            "orange", 
            "mdi:target"
        )
        
        return (
            patched_figure,
            styles["closed-freeform"],
            styles["circle"],
            styles["rectangle"],
            styles["pan-and-zoom"],
            annotation_store,
            notification,
        )

    # trigger can be either one of the four buttons (closed-freeform, circle, rectangle, pan-and-zoom or a key press
    trigger = ctx.triggered_id
    pressed_key = (
        keybind_event_listener.get("key", None) if keybind_event_listener else None
    )
    mode = None
    if trigger == "keybind-event-listener":

        if generate_class_modal_opened or generate_subvolume_modal_opened or any(edit_class_modal_opened) or any(edit_subvolume_modal_opened):
            # user is going to type on this page (on a modal) and we don't want to trigger this callback using keys
            raise PreventUpdate
        if (
            control_accordion_state is not None
            and "run-model" in control_accordion_state
        ):
            raise PreventUpdate

        if pressed_key in KEY_MODES:
            mode, trigger = KEY_MODES[pressed_key]
        else:
            # if the callback was triggered by pressing a key that is not in the `KEY_MODES`, stop the callback
            raise PreventUpdate

    active = {"backgroundColor": "#EAECEF"}
    inactive = {"border": "1px solid white"}

    patched_figure = Patch()

    # Define a dictionary to store the styles
    styles = {
        "closed-freeform": inactive,
        "circle": inactive,
        "rectangle": inactive,
        "pan-and-zoom": inactive,
    }

    if mode:
        patched_figure["layout"]["dragmode"] = mode
        annotation_store["dragmode"] = mode
        styles[trigger] = active
        notification = generate_notification(
            ANNOT_NOTIFICATION_MSGS[trigger], "indigo", ANNOT_ICONS[trigger]
        )
    else:
        # Trigger was a button press
        notification = no_update
        if trigger == "closed-freeform" and closed > 0:
            patched_figure["layout"]["dragmode"] = "drawclosedpath"
            annotation_store["dragmode"] = "drawclosedpath"
            styles[trigger] = active
        elif trigger == "circle" and circle > 0:
            patched_figure["layout"]["dragmode"] = "drawcircle"
            annotation_store["dragmode"] = "drawcircle"
            styles[trigger] = active
        elif trigger == "rectangle" and rect > 0:
            patched_figure["layout"]["dragmode"] = "drawrect"
            annotation_store["dragmode"] = "drawrect"
            styles[trigger] = active
        elif trigger == "pan-and-zoom" and pan_and_zoom > 0:
            patched_figure["layout"]["dragmode"] = "pan"
            annotation_store["dragmode"] = "pan"
            styles[trigger] = active

    # disable shape editing when in pan/zoom mode
    # if no shapes have been added yet,
    # none need to be set to not editable
    if fig and isinstance(fig, dict) and "layout" in fig and "shapes" in fig["layout"]:
        for shape in fig["layout"]["shapes"]:
            shape["editable"] = trigger != "pan-and-zoom"
        patched_figure["layout"]["shapes"] = fig["layout"]["shapes"]
    return (
        patched_figure,
        styles["closed-freeform"],
        styles["circle"],
        styles["rectangle"],
        styles["pan-and-zoom"],
        annotation_store,
        notification,
    )


@callback(
    Output("image-viewer", "figure", allow_duplicate=True),
    Input("current-class-selection", "data"),
    Input("image-selection-slider", "value"),
    prevent_initial_call=True,
)
def annotation_color(
    current_color,
    slider,
):
    """This callback is responsible for changing the color of the brush"""
    patched_figure = Patch()
    patched_figure["layout"]["newshape"]["fillcolor"] = current_color
    patched_figure["layout"]["newshape"]["line"]["color"] = current_color
    return patched_figure


@callback(
    Output("delete-all-warning", "opened"),
    Output(
        {"type": "annotation-class-store", "index": ALL}, "data", allow_duplicate=True
    ),
    Output("image-viewer", "figure", allow_duplicate=True),
    Input("clear-all", "n_clicks"),
    Input("modal-cancel-delete-button", "n_clicks"),
    Input("modal-continue-delete-button", "n_clicks"),
    State("delete-all-warning", "opened"),
    State({"type": "annotation-class-store", "index": ALL}, "data"),
    State("image-selection-slider", "value"),
    prevent_initial_call=True,
)
def open_warning_modal(
    delete, cancel_delete, continue_delete, opened, all_class_annotations, image_idx
):
    """
    This callback opens and closes the modal that warns you when you're deleting all annotations,
    and deletes all annotations on the current slice if the user confirms deletion.
    """
    if ctx.triggered_id in ["clear-all", "modal-cancel-delete-button"]:
        return not opened, all_class_annotations, no_update
    if ctx.triggered_id == "modal-continue-delete-button":
        image_idx = str(image_idx - 1)
        for a in all_class_annotations:
            # delete annotations from memory
            if image_idx in a["annotations"]:
                del a["annotations"][image_idx]
        # Update fig with patch so it looks like there are no more annotations without re-rerendering the image
        fig = Patch()
        fig["layout"]["shapes"] = []
        return not opened, all_class_annotations, fig
    else:
        return no_update, all_class_annotations, no_update


@callback(
    Output("generate-annotation-class-modal", "opened"),
    Output("create-annotation-class", "disabled"),
    Output("bad-label-color", "children"),
    Output("annotation-class-colorpicker", "value"),
    Input("generate-annotation-class", "n_clicks"),
    Input("create-annotation-class", "n_clicks"),
    Input("annotation-class-label", "value"),
    Input("annotation-class-colorpicker", "value"),
    State("generate-annotation-class-modal", "opened"),
    State({"type": "annotation-class-store", "index": ALL}, "data"),
    prevent_initial_call=True,
)
def open_annotation_class_modal(
    generate, create, new_label, new_color, opened, all_annotation_class_store
):
    """
    This callback opens and closes the modal that is used to create a new annotation class and checks
    if color and class name chosen are available
    """
    current_classes = [a["label"] for a in all_annotation_class_store]
    current_colors = [a["color"] for a in all_annotation_class_store]
    if ctx.triggered_id in ["annotation-class-label", "annotation-class-colorpicker"]:
        disable_class_creation = False
        error_msg = []
        if new_label in current_classes:
            disable_class_creation = True
            error_msg.append("Label Already in Use!")
            error_msg.append(html.Br())
        if new_label == "":
            disable_class_creation = True
            error_msg.append("Label name cannot be empty!")
            error_msg.append(html.Br())
        if new_label == "Unlabeled":
            disable_class_creation = True
            error_msg.append("Label name cannot be 'Unlabeled'")
            error_msg.append(html.Br())
        if new_color in current_colors:
            disable_class_creation = True
            error_msg.append("Color Already in use!")
        return no_update, disable_class_creation, error_msg, no_update
    # define 48 sample colors - keep the ones that don't already exist - suggest a random one for the color picker
    color_suggestions = px.colors.qualitative.Dark24 + px.colors.qualitative.Alphabet
    color_suggestions = [c for c in color_suggestions if c not in current_colors]
    random_color = random.choice(color_suggestions) if color_suggestions else "#DB0606"
    return not opened, False, "", random_color


@callback(
    Output({"type": "edit-annotation-class-modal", "index": MATCH}, "opened"),
    Output({"type": "save-edited-annotation-class-btn", "index": MATCH}, "disabled"),
    Output({"type": "bad-edit-label", "index": MATCH}, "children"),
    Output({"type": "edit-annotation-class-modal", "index": MATCH}, "title"),
    Output(
        {"type": "edit-annotation-class-text-input", "index": MATCH},
        "value",
        allow_duplicate=True,
    ),
    Output(
        {"type": "edit-annotation-class-colorpicker", "index": MATCH},
        "value",
        allow_duplicate=True,
    ),
    Input({"type": "edit-annotation-class", "index": MATCH}, "n_clicks"),
    Input({"type": "save-edited-annotation-class-btn", "index": MATCH}, "n_clicks"),
    Input({"type": "edit-annotation-class-text-input", "index": MATCH}, "value"),
    Input({"type": "edit-annotation-class-colorpicker", "index": MATCH}, "value"),
    State({"type": "edit-annotation-class-modal", "index": MATCH}, "opened"),
    State({"type": "annotation-class-store", "index": MATCH}, "data"),
    State({"type": "annotation-class-store", "index": ALL}, "data"),
    prevent_initial_call=True,
)
def open_edit_class_modal(
    edit_button,
    edit_modal,
    new_label,
    new_color,
    opened,
    class_to_edit,
    all_annotation_class_store,
):
    """
    This callback opens and closes the modal that allows you to relabel an existing
    annotation class and change its color and checks if the new class name/class color is available.
    """
    modal_title = f"Edit class: {class_to_edit['label']}"
    # add the current class name and color in the modal (in case user wants to only edit one thing)
    if ctx.triggered_id["type"] == "edit-annotation-class":
        return (
            not opened,
            no_update,
            no_update,
            no_update,
            class_to_edit["label"],
            class_to_edit["color"],
        )
    # check for duplicate color/duplicate label
    if ctx.triggered_id["type"] in [
        "edit-annotation-class-text-input",
        "edit-annotation-class-colorpicker",
    ]:
        # get all colors and labels
        current_classes = [a["label"] for a in all_annotation_class_store]
        current_colors = [a["color"] for a in all_annotation_class_store]
        # its ok to rename the current class color/label to its own name
        current_classes.remove(class_to_edit["label"])
        current_colors.remove(class_to_edit["color"])
        edit_disabled = False
        error_msg = []
        if new_label in current_classes:
            error_msg.append("Label Already in Use!")
            error_msg.append(html.Br())
            edit_disabled = True
        if new_label == "":
            error_msg.append("Label name cannot be empty!")
            error_msg.append(html.Br())
            edit_disabled = True
        if new_label == "Unlabeled":
            error_msg.append("Label name cannot be 'Unlabeled'!")
            error_msg.append(html.Br())
            edit_disabled = True
        if new_color in current_colors:
            error_msg.append("Color Already in use!")
            edit_disabled = True
        return no_update, edit_disabled, error_msg, modal_title, no_update, no_update
    return not opened, False, no_update, modal_title, no_update, no_update


@callback(
    Output({"type": "delete-annotation-class-modal", "index": MATCH}, "opened"),
    Output({"type": "delete-annotation-class-modal", "index": MATCH}, "title"),
    Output({"type": "cannot-delete-last-class-modal", "index": MATCH}, "opened"),
    Input({"type": "delete-annotation-class", "index": MATCH}, "n_clicks"),
    Input({"type": "modal-continue-delete-class-btn", "index": MATCH}, "n_clicks"),
    Input({"type": "modal-cancel-delete-class-btn", "index": MATCH}, "n_clicks"),
    Input({"type": "ok-to-not-delete-last-class-btn", "index": MATCH}, "n_clicks"),
    State({"type": "cannot-delete-last-class-modal", "index": MATCH}, "opened"),
    State({"type": "delete-annotation-class-modal", "index": MATCH}, "opened"),
    State({"type": "annotation-class-store", "index": MATCH}, "data"),
    State({"type": "annotation-class-store", "index": ALL}, "data"),
    prevent_initial_call=True,
)
def open_delete_class_modal(
    remove_class,
    continue_remove_class_modal,
    cancel_remove_class_modal,
    ok_not_delete_modal,
    cannot_delete_modal_opened,
    delete_modal_opened,
    class_to_delete,
    all_annotation_classes,
):
    """
    This callback opens and closes the modal that allows you to relabel an existing annotation class
    and triggers the delete_annotation_class() callback. It prevents the user from deleting the last class.
    """
    if len(all_annotation_classes) == 1:
        return no_update, no_update, not cannot_delete_modal_opened
    modal_title = f"Delete class: {class_to_delete['label']}"
    return not delete_modal_opened, modal_title, no_update


@callback(
    Output("image-viewer", "figure", allow_duplicate=True),
    Input({"type": "edit-class-store", "index": ALL}, "data"),
    State({"type": "annotation-class-store", "index": ALL}, "data"),
    State("image-selection-slider", "value"),
    prevent_initial_call=True,
)
def re_draw_annotations_after_editing_class_color(
    hide_show_click, all_annotation_class_store, image_idx
):
    """
    After editing a class color, the color is changed in the class-store, but the color change is not reflected
    on the image, so we must regenerate the annotations using Patch() so they show up in the right color.
    """
    fig = Patch()
    image_idx = str(image_idx - 1)
    all_annotations = []
    for a in all_annotation_class_store:
        if a["is_visible"] and "annotations" in a and image_idx in a["annotations"]:
            all_annotations += a["annotations"][image_idx]
    fig["layout"]["shapes"] = all_annotations
    return fig


@callback(
    Output({"type": "annotation-class-label", "index": MATCH}, "children"),
    Output({"type": "annotation-class-color", "index": MATCH}, "style"),
    Output({"type": "annotation-class-store", "index": MATCH}, "data"),
    Output({"type": "annotation-class", "index": MATCH}, "n_clicks"),
    Output({"type": "edit-class-store", "index": MATCH}, "data"),
    Input({"type": "save-edited-annotation-class-btn", "index": MATCH}, "n_clicks"),
    State({"type": "edit-annotation-class-text-input", "index": MATCH}, "value"),
    State({"type": "edit-annotation-class-colorpicker", "index": MATCH}, "value"),
    State({"type": "annotation-class-store", "index": MATCH}, "data"),
    prevent_initial_call=True,
)
def edit_annotation_class(edit_clicked, new_label, new_color, annotation_class_store):
    """
    This callback edits the name and color of an annotation class by updating class-store metadata. We also trigger
    edit-class-store so we can then redraw the annotations in re_draw_annotations_after_editing_class_color().
    """
    # update store meta data
    annotation_class_store["label"] = new_label
    annotation_class_store["color"] = new_color
    class_color_identifier = {
        "width": "25px",
        "height": "25px",
        "backgroundColor": new_color + "50",
        "margin": "5px",
        "borderRadius": "3px",
        "border": f"2px solid {new_color}",
    }
    # update color in previous annotation data
    for img_idx, annots in annotation_class_store["annotations"].items():
        for annots in annotation_class_store["annotations"][img_idx]:
            annots["line"]["color"] = new_color
            if "fillcolor" in annots:
                annots["fillcolor"] = new_color

    return new_label, class_color_identifier, annotation_class_store, 1, True


@callback(
    Output("annotation-class-label", "value"),
    Output("annotation-class-container", "children", allow_duplicate=True),
    Output("current-class-selection", "data"),
    Output("notifications-container", "children", allow_duplicate=True),
    Input("create-annotation-class", "n_clicks"),
    State("annotation-class-container", "children"),
    State("annotation-class-label", "value"),
    State("annotation-class-colorpicker", "value"),
    State({"type": "annotation-class-store", "index": ALL}, "data"),
    prevent_initial_call=True,
)
def add_annotation_class(
    create, current_classes, new_class_label, new_class_color, all_annotations_data
):
    """This callback adds a new annotation class with the same chosen color and label, and creates notification"""
    existing_ids = [annotation["class_id"] for annotation in all_annotations_data]
    current_classes.append(
        annotation_class_item(new_class_color, new_class_label, existing_ids)
    )

    notification = generate_notification_bg_icon_col(
        f"{new_class_label} class created & selected", new_class_color, "mdi:color"
    )
    return "", current_classes, new_class_color, notification


@callback(
    Output("image-viewer", "figure", allow_duplicate=True),
    Input({"type": "hide-show-class-store", "index": ALL}, "data"),
    State({"type": "annotation-class-store", "index": ALL}, "data"),
    State("image-selection-slider", "value"),
    prevent_initial_call=True,
)
def hide_show_annotations_on_fig(
    hide_show_click, all_annotation_class_store, image_idx
):
    """This callback hides or shows all annotations for a given class by Patching the figure accordingly"""
    fig = Patch()
    image_idx = str(image_idx - 1)
    all_annotations = []
    for a in all_annotation_class_store:
        if a["is_visible"] and "annotations" in a and image_idx in a["annotations"]:
            all_annotations += a["annotations"][image_idx]
    fig["layout"]["shapes"] = all_annotations
    return fig


@callback(
    Output(
        {"type": "annotation-class-store", "index": MATCH}, "data", allow_duplicate=True
    ),
    Output({"type": "hide-show-class-store", "index": MATCH}, "data"),
    Output({"type": "hide-annotation-class", "index": MATCH}, "children"),
    Input({"type": "hide-annotation-class", "index": MATCH}, "n_clicks"),
    State({"type": "annotation-class-store", "index": MATCH}, "data"),
    State({"type": "hide-show-class-store", "index": MATCH}, "data"),
    prevent_initial_call=True,
)
def hide_show_annotation_class(
    hide_show_click,
    annotation_class_store,
    hide_show_class_store,
):
    """
    This callback updates both the annotation-class-store (which contains the annotation data)
    and the hide-show-class-store which is only used to trigger the callback that will
    actually patch the figure: hide_show_annotations_on_fig().
    Also updates the hide/show icon accordingly.
    """
    is_visible = annotation_class_store["is_visible"]
    annotation_class_store["is_visible"] = not is_visible
    hide_show_class_store["is_visible"] = not is_visible
    if is_visible:
        updated_icon = DashIconify(icon="mdi:hide")
    else:
        updated_icon = DashIconify(icon="mdi:eye")
    return annotation_class_store, hide_show_class_store, updated_icon


@callback(
    Output("annotation-class-container", "children"),
    Input({"type": "deleted-class-store", "index": ALL}, "data"),
    State("annotation-class-container", "children"),
    prevent_initial_call=True,
)
def delete_annotation_class(is_deleted, all_classes):
    """This callback deletes the class from memory using the color from the deleted-class-store"""
    is_deleted = [x for x in is_deleted if x is not None]
    if is_deleted:
        is_deleted = is_deleted[0]
        updated_classes = [
            c for c in all_classes if c["props"]["id"]["index"] != is_deleted
        ]
        return updated_classes
    return no_update


@callback(
    Output({"type": "deleted-class-store", "index": MATCH}, "data"),
    Input({"type": "modal-continue-delete-class-btn", "index": MATCH}, "n_clicks"),
    State({"type": "annotation-class-store", "index": MATCH}, "data"),
    prevent_initial_call=True,
)
def clear_annotation_class(
    remove,
    annotation_class_store,
):
    """This callback updates the deleted-class-store with the id of the class to delete"""
    deleted_class = annotation_class_store["class_id"]
    return deleted_class


clientside_callback(
    """
    function dash_filters_clientside(brightness, contrast) {
        js_path = "#image-viewer > div.js-plotly-plot > div > div > svg:nth-child(1)"
        changeFilters(js_path, brightness, contrast)
        return ""
    }
    """,
    Output("dummy-output", "children", allow_duplicate=True),
    Input({"type": "slider", "index": "brightness"}, "value"),
    Input({"type": "slider", "index": "contrast"}, "value"),
    prevent_initial_call=True,
)


@callback(
    Output({"type": "slider", "index": MATCH}, "value", allow_duplicate=True),
    Input({"type": "reset", "index": MATCH}, "n_clicks"),
    prevent_initial_call=True,
)
def reset_filters(n_clicks):
    return 100


# TODO: check this when plotly is updated
clientside_callback(
    ClientsideFunction(namespace="clientside", function_name="delete_active_shape"),
    Output("image-viewer", "id", allow_duplicate=True),
    Input("keybind-event-listener", "event"),
    Input("keybind-event-listener", "n_events"),
    State("image-viewer", "id"),
    prevent_initial_call=True,
)


@callback(
    Output("notifications-container", "children"),
    Output("export-annotation-metadata", "data"),
    Output("export-annotation-mask", "data"),
    Input("export-annotation", "n_clicks"),
    State({"type": "annotation-class-store", "index": ALL}, "data"),
    State("annotation-store", "data"),
    prevent_initial_call=True,
)
def export_annotation(n_clicks, all_annotations, global_store):

    image_shape = global_store["image_shapes"][0]
    annotations = Annotations(all_annotations, image_shape)
    EXPORT_AS_SPARSE = False  # todo replace with input

    if annotations.has_annotations():
        metadata_file = {
            "content": json.dumps(annotations.get_annotations()),
            "filename": "annotation_metadata.json",
            "type": "application/json",
        }

        annotations.create_annotation_mask(sparse=EXPORT_AS_SPARSE)
        mask_data = annotations.get_annotation_mask_as_bytes()
        mask_file = dcc.send_bytes(mask_data, filename="annotation_masks.zip")

        notification_title = ANNOT_NOTIFICATION_MSGS["export"]
        notification_message = ANNOT_NOTIFICATION_MSGS["export-msg"]
        notification_color = "green"
    else:
        metadata_file, mask_file = no_update, no_update
        notification_title = ANNOT_NOTIFICATION_MSGS["export-fail"]
        notification_message = ANNOT_NOTIFICATION_MSGS["export-fail-msg"]
        notification_color = "red"
    notification_icon = ANNOT_ICONS["export"]
    notification = generate_notification(
        notification_title,
        notification_color,
        notification_icon,
        notification_message,
    )
    return notification, metadata_file, mask_file


@callback(
    Output("data-modal-save-status", "children"),
    Input("save-annotations", "n_clicks"),
    State("annotation-store", "data"),
    State({"type": "annotation-class-store", "index": ALL}, "data"),
    State("project-name-src", "value"),
    prevent_initial_call=True,
)
def save_data(n_clicks, global_store, all_annotations, image_src):
    """This callback is responsible for saving the annotation data to the store"""
    if not n_clicks:
        raise PreventUpdate

    if all_annotations:
        # TODO: save store to the server file-user system, this will be changed to DB later
        export_data = {
            "user": USER_NAME,
            "source": image_src,
            "time": time.strftime("%Y-%m-%d-%H:%M:%S"),
            "data": json.dumps(all_annotations),
        }
        # Convert export_data to JSON string
        export_data_json = json.dumps(export_data)

        # Append export_data JSON string to the file
        if export_data["data"] != "{}":
            with open(EXPORT_FILE_PATH, "a+") as f:
                f.write(export_data_json + "\n")
        return "Data saved!"
    return "No annotations to save!"


@callback(
    Output("data-management-modal", "opened"),
    Output("data-modal-save-status", "children", allow_duplicate=True),
    Input("open-data-management-modal-button", "n_clicks"),
    State("data-management-modal", "opened"),
    prevent_initial_call=True,
)
def toggle_save_load_modal(n_clicks, opened):
    return not opened, ""


@callback(
    Output("load-annotations-server-container", "children"),
    Input("open-data-management-modal-button", "n_clicks"),
    State("project-name-src", "value"),
    prevent_initial_call=True,
)
def populate_load_annotations_dropdown_menu_options(modal_opened, image_src):
    """
    This callback populates dropdown window with all saved annotation options for the given project name.
    It then creates buttons with info about the save, which when clicked, loads the data from the server.
    """
    if not modal_opened:
        raise PreventUpdate

    data = tiled_masks.DEV_load_exported_json_data(
        EXPORT_FILE_PATH, USER_NAME, image_src
    )
    if not data:
        return "No annotations found for the selected data source."

    buttons = []
    for item in data:
        annotations = item["data"]
        num_classes = len(annotations)
        buttons.append(
            dmc.Button(
                f"{num_classes} classes, created at {item['time']}",
                id={"type": "load-server-annotations", "index": item["time"]},
                variant="light",
            )
        )

    return dmc.Stack(
        buttons,
        spacing="xs",
        style={"overflow": "auto", "max-height": "300px"},
    )


@callback(
    Output("annotation-class-container", "children", allow_duplicate=True),
    Output("data-management-modal", "opened", allow_duplicate=True),
    Input({"type": "load-server-annotations", "index": ALL}, "n_clicks"),
    State("project-name-src", "value"),
    State("image-selection-slider", "value"),
    prevent_initial_call=True,
)
def load_and_apply_selected_annotations(selected_annotation, image_src, img_idx):
    """
    This callback is responsible for loading and applying the selected annotations when user selects them from the modal.
    """
    # this callback is triggered when the buttons are created, when that happens we can stop it
    if all([x is None for x in selected_annotation]):
        raise PreventUpdate

    selected_annotation_timestamp = json.loads(
        ctx.triggered[0]["prop_id"].split(".")[0]
    )["index"]

    # TODO : when quering from the server, load (data) for user, source, time
    data = tiled_masks.DEV_load_exported_json_data(
        EXPORT_FILE_PATH, USER_NAME, image_src
    )
    data = tiled_masks.DEV_filter_json_data_by_timestamp(
        data, str(selected_annotation_timestamp)
    )
    data = data[0]["data"]

    annotations = []
    for annotation_class in data:
        annotations.append(annotation_class_item(None, None, None, annotation_class))

    return annotations, False


@callback(
    Output("drawer-controls", "opened"),
    Output("drawer-controls-open-button", "style"),
    Input("drawer-controls-open-button", "n_clicks"),
    Input("drawer-controls", "opened"),
)
def open_controls_drawer(n_clicks, is_opened):
    if ctx.triggered_id == "drawer-controls-open-button":
        return True, no_update
    if ctx.triggered_id == "drawer-controls":
        if is_opened:
            return no_update, {"display": "none"}
        return no_update, {}
    return no_update, no_update


@callback(Output("project-name-src", "data"), Input("refresh-tiled", "n_clicks"))
def refresh_data_client(refresh_tiled):
    if refresh_tiled:
        tiled_datasets.refresh_data_client()
    data_options = [
        item for item in tiled_datasets.get_data_project_names() if "seg" not in item
    ]
    return data_options


@callback(
    Output("show-result-overlay-toggle", "checked"),
    Output("show-result-overlay-toggle", "disabled"),
    Output("seg-result-opacity-slider", "disabled"),
    Input("show-result-overlay-toggle", "checked"),
    Input("seg-results-train-store", "data"),
    Input("seg-results-inference-store", "data"),
)
def update_result_controls(toggle, seg_result_train, seg_result_inference):
    # Disable opacity slider if result overlay is unchecked
    if ctx.triggered_id == "show-result-overlay-toggle":
        checked = no_update
        # Must have been enabled to be source of trigger
        disable_toggle = no_update
        # Disable slider if toggle is unchecked
        disable_slider = not toggle
    # Trigger is a change in either a train or inference result
    else:
        if seg_result_train or seg_result_inference:
            checked = no_update
            disable_toggle = False
            disable_slider = False
        else:
            checked = False
            disable_toggle = True
            disable_slider = True
    return (
        checked,
        disable_toggle,
        disable_slider,
    )


@callback(
    Output("annotated-slices-selector", "data"),
    Output("annotated-slices-selector", "disabled"),
    Input({"type": "annotation-class-store", "index": ALL}, "data"),
    # TODO check if erasing an annotation via the erase triggers this CB (it should)
)
def update_current_annotated_slices_values(all_classes):
    all_annotated_slices = []
    for a in all_classes:
        all_annotated_slices += list(a["annotations"].keys())
    all_annotated_slices = sorted(list(set(all_annotated_slices)))
    dropdown_values = [
        {"value": int(slice) + 1, "label": f"Slice {str(int(slice) + 1)}"}
        for slice in all_annotated_slices
    ]
    disabled = True if len(dropdown_values) == 0 else False
    return dropdown_values, disabled


@callback(
    Output("model-parameters", "children"),
    Input("model-list", "value")
)
def update_model_parameters(model_name):
    model = models[model_name]
    if model["gui_parameters"]:
        # TODO: Retain old parameters if they exist
        item_list = ParameterItems(
            _id={"type": str(uuid.uuid4())}, json_blob=model["gui_parameters"]
        )
        return item_list
    else:
        return html.Div("Model has no parameters")


@callback(
    Output(
        {"type": MATCH, "param_key": "weights", "layer": "input", "name": "weights"},
        "error",
    ),
    State({"type": "annotation-class-store", "index": ALL}, "data"),
    Input(
        {"type": MATCH, "param_key": "weights", "layer": "input", "name": "weights"},
        "value",
    ),
)
def validate_class_weights(all_annotation_classes, weights):

    if weights is None:
        return "Provide a list with a float for each class"

    parsed_weights = weights.strip("[]").split(",")
    try:
        parsed_weights = [float(weight.strip()) for weight in parsed_weights]
        # All elements are floats, check if there are the correct number
        # (number of classes)
        if len(parsed_weights) != len(all_annotation_classes):
            return "This list of floats has the wrong number of entries"
        # All good
        return False
    except ValueError:
        # If there's any error in parsing or validation, return False
        return "Provide a list with a float for each class"


@callback(
    Output(
        {
            "type": MATCH,
            "param_key": "dilation_array",
            "layer": "input",
            "name": "dilation_array",
        },
        "error",
    ),
    Input(
        {
            "type": MATCH,
            "param_key": "dilation_array",
            "layer": "input",
            "name": "dilation_array",
        },
        "value",
    ),
)
def validate_dilation_array(dilation_array):

    if dilation_array is None:
        return "Provide a list of ints for dilation"

    parsed_dilation_array = dilation_array.strip("[]").split(",")
    try:
        parsed_dilation_array = [
            int(array_entry.strip()) for array_entry in parsed_dilation_array
        ]
        if len(parsed_dilation_array) == 0:
            return "Provide a list of ints for dilation"
        # Check if all elements in the list are floats
        return False
    except ValueError:
        # If there's any error in parsing or validation, return False
        return "Provide a list of ints for dilation"


def parse_svg_path_to_coords(path_string):
    """Parse SVG path string to list of (x, y) coordinates."""
    coords = []
    numbers = re.findall(r'[\d.]+', path_string)
    for i in range(0, len(numbers) - 1, 2):
        try:
            x, y = float(numbers[i]), float(numbers[i + 1])
            coords.append((x, y))
        except (ValueError, IndexError):
            continue
    return coords


def annotation_within_subvolume_bounds(annotation, box):
    """
    Check if an annotation falls within the subvolume bounds.
    """
    x_min, x_max = box['x_start'], box['x_end']
    y_min, y_max = box['y_start'], box['y_end']
    
    print(f"        Checking bounds: annotation type={annotation.get('type')}")
    print(f"        Subvolume bounds: x=[{x_min}, {x_max}], y=[{y_min}, {y_max}]")
    
    if annotation.get("type") == "path":
        # For freeform paths, check if any point is within bounds
        path = annotation.get("path", "")
        if path:
            coords = parse_svg_path_to_coords(path)
            print(f"        Path has {len(coords)} coordinates")
            for i, (x, y) in enumerate(coords[:5]):  # Check first 5 points
                within_bounds = x_min <= x <= x_max and y_min <= y <= y_max
                print(f"        Point {i}: ({x:.1f}, {y:.1f}) - {'IN' if within_bounds else 'OUT'}")
                if within_bounds:
                    return True
            print(f"        No path points within bounds")
            return False
    
    elif annotation.get("type") == "circle":
        # Check if circle center is within bounds
        x0, y0 = annotation.get("x0", 0), annotation.get("y0", 0)
        print(f"        Circle center: ({x0:.1f}, {y0:.1f})")
        within_bounds = x_min <= x0 <= x_max and y_min <= y0 <= y_max
        print(f"        Circle within bounds: {within_bounds}")
        return within_bounds
    
    elif annotation.get("type") == "rect":
        # Check if rectangle overlaps with subvolume bounds
        rect_x0, rect_y0 = annotation.get("x0", 0), annotation.get("y0", 0)
        rect_x1, rect_y1 = annotation.get("x1", 0), annotation.get("y1", 0)
        print(f"        Rectangle: ({rect_x0:.1f}, {rect_y0:.1f}) to ({rect_x1:.1f}, {rect_y1:.1f})")
        
        # Check for overlap
        overlaps = not (rect_x1 < x_min or rect_x0 > x_max or rect_y1 < y_min or rect_y0 > y_max)
        print(f"        Rectangle overlaps: {overlaps}")
        return overlaps
    
    print(f"        Unknown annotation type: {annotation.get('type')}")
    return False


@callback(
    Output("notifications-container", "children", allow_duplicate=True),
    Input("train-subvolumes-btn", "n_clicks"),
    State({"type": "annotation-class-store", "index": ALL}, "data"),
    State({"type": "annotation-subvolume-store", "subvolume_id": ALL}, "data"),
    prevent_initial_call=True,
)
def extract_subvolume_annotations(
    n_clicks,
    all_annotation_class_store,
    all_subvolume_stores,
):
    """
    Step 1: Extract and log all annotations that fall within defined subvolumes.
    """
    print("=== EXTRACTING SUBVOLUME ANNOTATIONS ===")
    
    if not n_clicks:
        raise PreventUpdate
    
    print(f"Button clicked {n_clicks} times")
    print(f"Number of annotation classes: {len(all_annotation_class_store) if all_annotation_class_store else 0}")
    print(f"Number of subvolumes: {len(all_subvolume_stores) if all_subvolume_stores else 0}")
    
    if not all_annotation_class_store:
        print("ERROR: No annotation classes found")
        return generate_notification_bg_icon_col("No annotation classes found", "red", "mdi:alert")
    
    if not all_subvolume_stores:
        print("ERROR: No subvolumes found")
        return generate_notification_bg_icon_col("No subvolumes found", "red", "mdi:alert")
    
    # Log annotation class details
    print("\n--- ANNOTATION CLASSES ---")
    for i, class_store in enumerate(all_annotation_class_store):
        class_id = class_store.get('class_id', 'unknown')
        class_name = class_store.get('label', 'unknown')
        class_color = class_store.get('color', 'unknown')
        annotations = class_store.get("annotations", {})
        print(f"Class {i}: ID={class_id}, Name='{class_name}', Color={class_color}")
        print(f"  Has annotations on {len(annotations)} slices: {list(annotations.keys())[:5]}{'...' if len(annotations) > 5 else ''}")
    
    total_annotations_found = 0
    
    for subvolume_idx, subvolume_store in enumerate(all_subvolume_stores):
        print(f"\n=== PROCESSING SUBVOLUME {subvolume_idx + 1}/{len(all_subvolume_stores)} ===")
        
        if not subvolume_store.get("box"):
            print(f"SKIPPING: No box defined for subvolume {subvolume_store.get('subvolume_label', 'unknown')}")
            continue
        
        box = subvolume_store["box"]
        subvolume_label = subvolume_store.get("subvolume_label", "unknown")
        subvolume_id = subvolume_store.get("subvolume_id", "unknown")
        
        print(f"Subvolume: '{subvolume_label}' (ID: {subvolume_id})")
        print(f"Box coordinates:")
        print(f"  X: {box['x_start']} to {box['x_end']} (width: {box['x_end'] - box['x_start']})")
        print(f"  Y: {box['y_start']} to {box['y_end']} (height: {box['y_end'] - box['y_start']})")
        print(f"  Z: {box['top_slice']} to {box['bottom_slice']} (depth: {box['bottom_slice'] - box['top_slice'] + 1})")
        
        subvolume_annotations = 0
        
        # Check each annotation class
        for class_idx, class_store in enumerate(all_annotation_class_store):
            class_name = class_store.get("label", "unknown")
            class_id = class_store.get("class_id", "unknown")
            class_annotations = class_store.get("annotations", {})
            
            print(f"\n  --- CLASS: {class_name} (ID: {class_id}) ---")
            print(f"  Total slices with annotations: {len(class_annotations)}")
            
            class_subvolume_annotations = 0
            slices_in_subvolume = 0
            
            # Check each slice in the subvolume Z range
            for z_slice in range(box['top_slice'], box['bottom_slice'] + 1):
                slice_key = str(z_slice)
                
                if slice_key in class_annotations:
                    slice_annotations = class_annotations[slice_key]
                    slices_in_subvolume += 1
                    print(f"    Slice {z_slice}: {len(slice_annotations)} total annotations")
                    
                    # Check which annotations fall within subvolume XY bounds
                    annotations_in_bounds = 0
                    for ann_idx, annotation in enumerate(slice_annotations):
                        print(f"      --- Annotation {ann_idx + 1}/{len(slice_annotations)} ---")
                        if annotation_within_subvolume_bounds(annotation, box):
                            annotations_in_bounds += 1
                            print(f"      RESULT: IN BOUNDS ✓")
                        else:
                            print(f"      RESULT: OUT OF BOUNDS ✗")
                    
                    class_subvolume_annotations += annotations_in_bounds
                    if annotations_in_bounds > 0:
                        print(f"    --> {annotations_in_bounds} annotations within subvolume bounds")
                    else:
                        print(f"    --> No annotations within bounds")
            
            print(f"  Class '{class_name}' summary:")
            print(f"    Slices in subvolume range: {slices_in_subvolume}")
            print(f"    Total annotations in subvolume: {class_subvolume_annotations}")
            subvolume_annotations += class_subvolume_annotations
        
        print(f"\nSubvolume '{subvolume_label}' TOTAL: {subvolume_annotations} annotations")
        total_annotations_found += subvolume_annotations
    
    print(f"\n=== FINAL SUMMARY ===")
    print(f"Total annotations found across all subvolumes: {total_annotations_found}")
    
    return generate_notification_bg_icon_col(
        f"Found {total_annotations_found} annotations in subvolumes - check console for details", 
        "blue", 
        "mdi:information"
    )


