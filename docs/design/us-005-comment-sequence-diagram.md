# Sequence Diagram: Add, Edit, Remove and View a Picture's Comment (US-005)

Scope: the four flows of US-005: saving a comment (add or edit) from the gallery, removing a comment from the gallery, showing a comment in the gallery, and showing a collapsed comment in the random viewer and slideshow. Requirements come from `docs/requirements/US-005-picture-comment.md` (AC 1–18 plus the edge cases listed under its assumptions).

This was written as a design before the code, and the implementation on `feature/comments` now follows it: every route and page function named below exists in `app.py` or `templates/index.html` under the same name. The implementation also adds small page helpers that the diagrams do not draw: `hasComment`, `setCommentMessage`, `renderGalleryComment` (called by `updateGalleryDisplay`), `sendCommentRequest` and `refreshAfterStaleComment` (D1 12a–16a, D2 7a–9a). Server tests: `tests/test_comments.py`. Update this file if the code changes.

## The central design decision: how a comment is stored

US-005 leaves "how a comment is represented on a picture's stored record" to the design. **Decision: an optional string field `comment` on the picture record in `data.json`.**

- A record with a comment looks like `{"id": 1730..., "filename": "1730....jpg", "tags": ["nature", "tree"], "comment": "Love the rim light.\nPractice: edge lighting on hair."}`.
- A record with no comment has **no `comment` key at all**. Removing a comment deletes the key instead of setting it to `""` or `null`, so a picture without a comment always has the same keys it has today. This is the same choice US-004 made for `trashed` (absent key = default state).
- A record without the key has no comment. The existing records, and every record created by single upload or ZIP import, therefore load as "no comment" with no migration and no new required field (AC 16; data model I7, I8).
- The stored value is the **trimmed** text: outer whitespace is removed before the length check and before saving, inner spaces and line breaks are stored exactly (AC 4). A stored `comment` is therefore always 1–1,000 characters and never starts or ends with whitespace (new data model invariant I10).
- Because a record can hold only one `comment` key, "zero or one comment per picture" (AC 1, 2) is enforced by the shape of the data, not by a check that code could forget.

| Alternative considered | Why it was rejected |
|------------------------|---------------------|
| A separate `comments.json` mapping id → text | US-005 requires `data.json` plus `uploads/` to stay the only persistence. Two files could also drift apart: a crash between writing them could leave a comment for a deleted picture, or lose one on a save. |
| A `comments: []` list on the record | Suggests that more than one comment is possible, which the story rules out. Code would need an extra "at most one element" check, and every display would have to unwrap a list. |
| Always store `"comment": ""` (or `null`) for "no comment" | Every existing record would need a migration, or the code would need to handle three states (missing, empty, text) instead of two. |
| Store the comment as a special tag (e.g. `note:...`) | Directly violates AC 13 and AC 14: tags are searchable and a comment must never be. |

## Design rules these diagrams follow

- **R1 - Nothing is stored until Save or a confirmed Remove.** The comment editor works on a `<textarea>`; typing, Cancel, Previous/Next and reloading the gallery never send a request. Remove asks for confirmation first, and a cancelled confirmation sends nothing (AC 9).
- **R2 - Save replaces, never appends.** The request carries the complete new text; the server overwrites `picture['comment']`. No earlier text is kept anywhere once a save succeeds (AC 2; story scope).
- **R3 - One validation rule, applied on both sides.** Trim outer whitespace; reject if nothing is left ("A comment cannot be empty."); reject if more than 1,000 characters are left ("A comment cannot be longer than 1,000 characters."). The page checks first so the Owner sees the message at once. The server checks again and is the authority, so a hand-made request can never store an empty, padded or oversized comment (AC 4–7).
- **R4 - Same lock, same atomic save as US-001, US-002 and US-004.** Every comment change runs load → change one record in memory → `save_data()` (temp file, `fsync`, `os.replace`) inside `data_lock`, with one write per action. A rejected save never writes, so the stored comment and tags are exactly as they were (AC 5, 7, story dependency on rejected saves; data model I5).
- **R5 - The id and state are checked inside the lock.** `404` means the record is gone (permanently deleted). `409` means it is in the trash. In both cases the page closes the editor and reloads the gallery so it shows only pictures that still exist (AC 17; US-004 R5 "a stale view never fails silently").
- **R6 - A comment is never searchable.** `get_pictures` and `get_random_picture` keep filtering on `img['tags']` only; no code path passes comment text to `normalize_tags` or to a filter, and no filter control for comments is added (AC 13, 14). This rule needs **no change** to the filter code; it is written down so that no one adds one later.
- **R7 - Collapse/expand is page-only state.** In the random viewer and slideshow the comment is rendered inside a `<details>` element that is reset to closed every time a new picture is shown. Opening or closing it runs no JavaScript request and is never saved (AC 11, 12).
- **R8 - Comment text is displayed as text, never as HTML.** Every display sets `textContent` (not `innerHTML`) and uses CSS `white-space: pre-wrap`, so line breaks show as written and text like `<b>` or `<script>` is shown literally.
- **R9 - At most one gallery editor is open, and leaving the picture closes it.** Opening the comment editor closes the tag editor, and opening the tag editor closes the comment editor. `updateGalleryDisplay()`, which runs on Previous/Next, after a delete, after `loadGallery()` and after every save, closes **both** editors, so an unsaved comment can never stay open beside, or carry over to, a different picture. Closing always discards the textarea text without a request (AC 9).
- **R10 - A picture that leaves a view takes its comment with it.** Whenever a view stops showing a picture, it clears that picture's comment in the same step. In the gallery, `updateGalleryDisplay()` re-renders the comment from the new current picture (and the whole `galleryViewer`, comment included, is hidden when no pictures are left). In the random viewer and slideshow, `deleteRandomPicture()` and `deleteTimerPicture()` call `clearViewerComment()` **as soon as the Owner confirms, before the request is sent**, so no later branch (an error, or the slideshow finding no next picture) can leave a trashed picture's comment on screen (AC 18; US-004 AC 20). See Diagram 3, steps 13–17, and "Changes to existing page functions".

## Diagram 1: Add or edit a comment (gallery)

Add and edit are the same flow. The only difference is what the editor starts with: empty for a picture with no comment, the stored text for a picture with one.

```
  [ Owner ]           [ :GalleryPage ]           [ :AppRoutes ]            [ :DataStore ]
      |                       |                         |                         |
      | 1. click "Add Comment" / "Edit Comment"         |                         |
      |---------------------->|                         |                         |
      |                       |---+  2. openCommentEditor(): textarea = current.comment || ""
      |                       |<--+                     |                         |
      | 3. editor: textarea, "n / 1000" counter, Save, Cancel                     |
      |< - - - - - - - - - - -|                         |                         |
      |                       |                         |                         |
+--loop [Owner types; no request is sent] ----------------------------------------------------+
      |                       |---+  4. updateCommentCounter(): count trimmed text|
      |                       |<--+                     |                         |
+---------------------------------------------------------------------------------------------+
      |                       |                         |                         |
+--alt [Cancel, Previous/Next, delete, reload the gallery, or open the tag editor] -----------+
      |                       |---+  5a. closeCommentEditor(): text discarded     |
      |                       |<--+                     |                         |
+--else [click "Save"] -----------------------------------------------------------------------+
      | 5. click "Save"       |                         |                         |
      |---------------------->|                         |                         |
      |                       |---+  6. saveComment(): text = value.trim(); check length
      |                       |<--+                     |                         |
+--alt [nothing left after trimming, or more than 1,000 characters] --------------------------+
      | 7a. "A comment cannot be empty." / "...longer than 1,000 characters."     |
      |< - - - - - - - - - - -|                         |                         |
+--else [1 to 1,000 characters] --------------------------------------------------------------+
      |                       | 7. PUT /api/pictures/<id>/comment {comment}       |
      |                       |------------------------>|                         |
      |                       |                         |---+  8. update_picture_comment(): validate
      |                       |                         |<--+                     |
+--alt [not a string, empty after strip(), or over 1,000 characters] -------------------------+
      |                       | 9a. 400 {error}         |                         |
      |                       |< - - - - - - - - - - - -|                         |
      | 10a. show error; editor stays open with the Owner's text                  |
      |< - - - - - - - - - - -|                         |                         |
+--else [valid] ------------------------------------------------------------------------------+
      |                       |                         |---+  9. acquire data_lock
      |                       |                         |<--+                     |
      |                       |                         | 10. load_data()         |
      |                       |                         |------------------------>|
      |                       |                         | 11. records             |
      |                       |                         |< - - - - - - - - - - - -|
+--alt [no record has this id, or the record is trashed] -------------------------------------+
      |                       | 12a. 404 / 409 {error}  |                         |
      |                       |< - - - - - - - - - - - -|                         |
      |                       |---+  13a. closeCommentEditor()                    |
      |                       |<--+                     |                         |
      |                       | 14a. GET /api/pictures?tags=<filter>              |
      |                       |------------------------>|                         |
      |                       | 15a. active pictures (this one absent)            |
      |                       |< - - - - - - - - - - - -|                         |
      | 16a. gallery refreshed + "This picture no longer exists..."               |
      |< - - - - - - - - - - -|                         |                         |
+--else [record is active] -------------------------------------------------------------------+
      |                       |                         |---+  12. picture['comment'] = text
      |                       |                         |<--+                     |
      |                       |                         | 13. save_data(records)  |
      |                       |                         |------------------------>|
      |                       |                         | 14. saved (tmp, fsync, os.replace)
      |                       |                         |< - - - - - - - - - - - -|
      |                       |                         |---+  15. release data_lock
      |                       |                         |<--+                     |
      |                       | 16. 200 {success, picture}                        |
      |                       |< - - - - - - - - - - - -|                         |
      |                       |---+  17. galleryImages[i] = picture; close editor |
      |                       |<--+                     |                         |
      | 18. comment shown under the tags, fully expanded|                         |
      |< - - - - - - - - - - -|                         |                         |
+---------------------------------------------------------------------------------------------+
+---------------------------------------------------------------------------------------------+
+---------------------------------------------------------------------------------------------+
+---------------------------------------------------------------------------------------------+
```

## Diagram 2: Remove a comment (gallery)

```
  [ Owner ]           [ :GalleryPage ]           [ :AppRoutes ]            [ :DataStore ]
      |                       |                         |                         |
      | 1. click "Remove Comment" (only shown when the picture has one)           |
      |---------------------->|                         |                         |
      |                       |---+  2. confirm("Remove this picture's comment?") |
      |                       |<--+                     |                         |
+--alt [Owner cancels or dismisses] ----------------------------------------------------------+
      |                       |---+  3a. nothing sent; comment still shown        |
      |                       |<--+                     |                         |
+--else [Owner confirms] ---------------------------------------------------------------------+
      |                       | 3. DELETE /api/pictures/<id>/comment              |
      |                       |------------------------>|                         |
      |                       |                         |---+  4. delete_picture_comment(): acquire data_lock
      |                       |                         |<--+                     |
      |                       |                         | 5. load_data()          |
      |                       |                         |------------------------>|
      |                       |                         | 6. records              |
      |                       |                         |< - - - - - - - - - - - -|
+--alt [no record has this id, or the record is trashed] -------------------------------------+
      |                       | 7a. 404 / 409 {error}   |                         |
      |                       |< - - - - - - - - - - - -|                         |
      |                       |---+  8a. loadGallery() (as Diagram 1, 14a-15a)    |
      |                       |<--+                     |                         |
      | 9a. gallery refreshed + message                 |                         |
      |< - - - - - - - - - - -|                         |                         |
+--else [record is active] -------------------------------------------------------------------+
      |                       |                         |---+  7. picture.pop('comment', None)
      |                       |                         |<--+                     |
      |                       |                         | 8. save_data(records)   |
      |                       |                         |------------------------>|
      |                       |                         | 9. saved                |
      |                       |                         |< - - - - - - - - - - - -|
      |                       |                         |---+  10. release data_lock
      |                       |                         |<--+                     |
      |                       | 11. 200 {success, picture}  (no comment key)      |
      |                       |< - - - - - - - - - - - -|                         |
      |                       |---+  12. galleryImages[i] = picture               |
      |                       |<--+                     |                         |
      | 13. no comment shown; "Add Comment" button offered again                  |
      |< - - - - - - - - - - -|                         |                         |
+---------------------------------------------------------------------------------------------+
+---------------------------------------------------------------------------------------------+
```

## Diagram 3: Show a comment in the random viewer or slideshow (collapsed by default)

The gallery needs no diagram of its own for display: `updateGalleryDisplay()` sets the comment's `textContent` (or hides the element when there is no `comment` key), with nothing to expand (AC 10). The random viewer and slideshow differ only in the collapse behavior shown here. Both already receive the full record, `comment` included, from `get_random_picture`, so no server change is needed for display.

```
  [ Owner ]        [ :ViewerPage ]              [ :AppRoutes ]            [ :DataStore ]
      |                    |                          |                         |
      | 1. "Give Me Random Picture" / slideshow timer tick                      |
      |------------------->|                          |                         |
      |                    | 2. GET /api/pictures/random?tags=..&exclude_ids=.. |
      |                    |------------------------->|                         |
      |                    |                          | 3. load_data()          |
      |                    |                          |------------------------>|
      |                    |                          | 4. records              |
      |                    |                          |< - - - - - - - - - - - -|
      |                    |                          |---+  5. active only; filter on tags only (R6)
      |                    |                          |<--+                     |
      |                    | 6. 200 {id, filename, tags, comment?}              |
      |                    |< - - - - - - - - - - - - |                         |
      |                    |---+  7. renderViewerComment(picture): details.open = false
      |                    |<--+                          |                     |
+--alt [record has a comment] ----------------------------------------------------------------+
      | 8a. image, tags, collapsed "Comment" with expand control                |
      |< - - - - - - - - - |                          |                         |
+--opt [Owner clicks the expand / collapse control] ------------------------------------------+
      |  9. click "Comment"|                          |                         |
      |------------------->|                          |                         |
      |                    |---+  10. browser toggles <details>; no request, nothing saved
      |                    |<--+                          |                     |
      | 11. full text shown / hidden                  |                         |
      |< - - - - - - - - - |                          |                         |
+---------------------------------------------------------------------------------------------+
+--else [record has no comment key] ----------------------------------------------------------+
      | 8b. image and tags; comment area hidden       |                         |
      |< - - - - - - - - - |                          |                         |
+---------------------------------------------------------------------------------------------+
      |                    |                          |                         |
      | 12. next picture (button, timer tick): back to step 2; step 7 closes the comment again
      |                    |                          |                         |
+--opt [Owner clicks "Delete This Picture" and confirms] -------------------------------------+
      | 13. confirm the move to the trash             |                         |
      |------------------->|                          |                         |
      |                    |---+  14. clearViewerComment(): close, empty and hide, BEFORE the request
      |                    |<--+                      |                         |
      |                    | 15. DELETE /api/pictures/<id> (US-004, unchanged)  |
      |                    |------------------------->|                         |
      |                    | 16. 200, or 404 / 409 {error}                      |
      |                    |< - - - - - - - - - - - - |                         |
      | 17. random viewer: placeholder; slideshow: next picture via steps 2-7   |
      |< - - - - - - - - - |                          |                         |
+---------------------------------------------------------------------------------------------+
```

## Notation

- header row: participants. `Owner` is the human using the browser; `:Type` participants are parts of the running app
- vertical line: lifeline (time flows downward)
- `------>` solid arrow: synchronous call or request
- `< - - -` dashed arrow: return or response
- `|---+` / `|<--+`: self-call (the participant runs one of its own functions); long labels run past the lifelines to their right
- `+--alt [...]` / `+--else [...]`: alternative fragment; exactly one branch runs
- `+--opt [...]`: optional fragment; runs zero or one time
- `+--loop [...]`: repeated fragment
- a full-width `+-----+` line closes the innermost open fragment
- messages are numbered in time order within each diagram; a letter suffix (`5a`, `12a`, `8b` ...) marks a step in an alternative branch
- in every error branch, leaving the `with data_lock:` block releases the lock and nothing is saved; that release is not drawn separately

## Scenario

- **Use case:** US-005, add, edit, remove and view one comment on a picture (no `UC-###` assigned yet; this story is the origin of those IDs)
- **Preconditions:** the app is running; `data.json` is readable; the gallery, random viewer or slideshow is showing at least one active picture.
- **Outcome (Save succeeds):** that picture's record holds `"comment": <trimmed text>`, replacing any earlier text; no other key of that record and no other record changes; the gallery shows the text at once.
- **Outcome (Remove succeeds):** the `comment` key is gone from that record, so the record is exactly `{id, filename, tags}` again (plus `trashed` if that ever applied); every view shows no comment and the gallery offers **Add Comment**.
- **Outcome (Cancel, navigate away, or dismiss the Remove confirmation):** no request is sent and `data.json` is unchanged.
- **Outcome (rejected Save or Remove):** `data.json` is unchanged and a message explains why: the comment is empty, it is over 1,000 characters, or the picture no longer exists.
- **Outcome (expand/collapse in the viewer or slideshow):** nothing is sent or stored; the next picture shown starts collapsed.

## Participants

| Participant | Responsibility in these scenarios | Where in the code |
|-------------|-----------------------------------|-------------------|
| Owner | Adds, edits, removes, expands and collapses comments; confirms or cancels. Single user, unauthenticated. | — |
| :GalleryPage | The gallery's JavaScript. Holds `galleryImages` and `galleryIndex`; shows the comment, the comment editor and messages; sends the request on Save or a confirmed Remove. | `templates/index.html`: existing (changed) `updateGalleryDisplay`, `openTagEditor`; existing (unchanged) `loadGallery`, `prevGalleryImage`, `nextGalleryImage`, `closeTagEditor`; new (proposed) `openCommentEditor`, `updateCommentCounter`, `saveComment`, `removeComment`, `closeCommentEditor`, `trimmedLength` |
| :ViewerPage | The random viewer's and slideshow's JavaScript. Renders the comment collapsed for each new picture and clears it when the picture is deleted from that view. | existing (changed) `getRandomPicture`, `loadTimerPicture`, `deleteRandomPicture`, `deleteTimerPicture`; existing (unchanged) `moveToTrash`; new (proposed) `renderViewerComment(picture, detailsId)`, `clearViewerComment(detailsId)` |
| :AppRoutes | The Flask routes. Owns `data_lock`, validates the text, checks the picture's state, and changes one record. | existing `get_pictures`, `get_random_picture`, `find_picture`, `is_active`; new (proposed) `update_picture_comment` (`PUT /api/pictures/<id>/comment`), `delete_picture_comment` (`DELETE /api/pictures/<id>/comment`), helper `clean_comment` |
| :DataStore | Reads and writes the whole archive. | `app.py`: `load_data`, `save_data` |

## Changes to existing page functions

These are the edits to code that already exists in `templates/index.html`. Without them, the new comment functions alone would fail AC 9 and AC 18.

| Function | Change | Requirement |
|----------|--------|-------------|
| `updateGalleryDisplay()` | Call `closeCommentEditor()` next to the existing `closeTagEditor()`. Then render the current picture's comment: set `galleryComment.textContent`, hide the element when there is no `comment` key, and show **Add Comment** or **Edit Comment** + **Remove Comment** accordingly. Because Previous/Next, `deleteGalleryPicture()`, `loadGallery()` and every save all end in this function, they all close the comment editor without needing their own change. | AC 8, 9, 10, 18; R9, R10 |
| `openTagEditor()` | Call `closeCommentEditor()` first. | AC 9; R9 |
| `getRandomPicture()`, `loadTimerPicture()` | After setting the tags, call `renderViewerComment(picture, "randomComment")` / `renderViewerComment(picture, "timerComment")`. | AC 11, 12; R7 |
| `deleteRandomPicture()` | Inside the `if (confirm(...))` block, call `clearViewerComment("randomComment")` **before** `await moveToTrash(...)`. | AC 18; R10 |
| `deleteTimerPicture()` | Inside the `if (confirm(...))` block, call `clearViewerComment("timerComment")` **before** `await moveToTrash(...)`. This matters because `loadTimerPicture()` returns early when no picture is left, so it would never overwrite the old comment. | AC 18; R10 |

Placement: the comment display, its buttons, the comment editor and its message element go **inside** `#galleryViewer`, next to the tag editor, so hiding the gallery viewer hides all of them. The viewer comments are `<details id="randomComment">` inside `#randomViewerContainer` and `<details id="timerComment">` inside `#timerViewerContainer`, each placed after the tags line.

## Messages

### Diagram 1: add or edit

| # | From → To | Message | Kind |
|---|-----------|---------|------|
| 1 | Owner → :GalleryPage | click **Add Comment** (picture has no `comment` key) or **Edit Comment** (it has one) | call |
| 2 | :GalleryPage → itself | `openCommentEditor()`: closes the tag editor if open; fills the textarea with `current.comment` or `""` | self-call |
| 3 | :GalleryPage → Owner | editor: multi-line textarea, live `n / 1000` counter, **Save**, **Cancel** | return |
| 4 | :GalleryPage → itself | `updateCommentCounter()` on each keystroke: shows `trimmedLength(value)`; turns red past 1,000. No request. | self-call |
| 5a | :GalleryPage → itself | `closeCommentEditor()`: called by **Cancel**, by `updateGalleryDisplay()` (Previous/Next, delete, `loadGallery()`) and by `openTagEditor()`; textarea cleared and hidden; **no request is sent** (AC 9; R9) | self-call |
| 5 | Owner → :GalleryPage | click **Save** | call |
| 6 | :GalleryPage → itself | `saveComment()`: `text = textarea.value.trim()`; length counted as `[...text].length` (code points, matching Python's `len`) | self-call |
| 7a | :GalleryPage → Owner | "A comment cannot be empty." or "A comment cannot be longer than 1,000 characters."; editor stays open, nothing sent (AC 5, 7) | return |
| 7 | :GalleryPage → :AppRoutes | `PUT /api/pictures/<id>/comment` with JSON `{"comment": text}` | call |
| 8 | :AppRoutes → itself | `update_picture_comment(id)`: `clean_comment(body.get('comment'))`: must be a `str`; `text = value.strip()`; `1 <= len(text) <= 1000` | self-call |
| 9a | :AppRoutes → :GalleryPage | `400 {"error": "A comment cannot be empty."}`, `"A comment cannot be longer than 1,000 characters."`, or `"A comment must be text."` | return |
| 10a | :GalleryPage → Owner | the error is shown; the editor stays open with the Owner's text | return |
| 9 | :AppRoutes → itself | `with data_lock:` acquires the lock | self-call |
| 10–11 | :AppRoutes ↔ :DataStore | `load_data()` → all records (raises `StoreError` if corrupt; see Error paths) | call / return |
| 12a | :AppRoutes → :GalleryPage | `404 {"error": "This picture no longer exists."}`, or `409 {"error": "This picture no longer exists in the gallery; it is in the trash."}` (AC 17) | return |
| 13a | :GalleryPage → itself | `closeCommentEditor()` | self-call |
| 14a–15a | :GalleryPage ↔ :AppRoutes | `loadGallery()`: `GET /api/pictures?tags=<current filter>` → the active pictures, without this one | call / return |
| 16a | :GalleryPage → Owner | refreshed gallery plus the error message | return |
| 12 | :AppRoutes → itself | `picture['comment'] = text`: overwrites any earlier text; `id`, `filename`, `tags`, array position untouched (AC 2, 14, 15) | self-call |
| 13–14 | :AppRoutes ↔ :DataStore | `save_data(records)`: one atomic write (temp file, `fsync`, `os.replace`) | call / return |
| 15 | :AppRoutes → itself | leaving the `with` block releases `data_lock` | self-call |
| 16 | :AppRoutes → :GalleryPage | `200 {"success": true, "picture": {id, filename, tags, comment}}` | return |
| 17 | :GalleryPage → itself | `galleryImages[galleryIndex] = picture`; `closeCommentEditor()`; `updateGalleryDisplay()` | self-call |
| 18 | :GalleryPage → Owner | the comment under the tags, full text, no expand control, line breaks kept (`textContent` + `white-space: pre-wrap`) (AC 1, 10) | return |

### Diagram 2: remove

| # | From → To | Message | Kind |
|---|-----------|---------|------|
| 1 | Owner → :GalleryPage | click **Remove Comment** (the button is hidden when the picture has no comment) | call |
| 2 | :GalleryPage → itself | `removeComment()`: `confirm("Remove this picture's comment?")` | self-call |
| 3a | :GalleryPage → itself | cancelled or dismissed: no request is sent; the comment is still shown and stored (AC 9) | self-call |
| 3 | :GalleryPage → :AppRoutes | `DELETE /api/pictures/<id>/comment` | call |
| 4 | :AppRoutes → itself | `delete_picture_comment(id)`: `with data_lock:` | self-call |
| 5–6 | :AppRoutes ↔ :DataStore | `load_data()` → all records | call / return |
| 7a | :AppRoutes → :GalleryPage | `404` / `409` with the same messages as Diagram 1, 12a | return |
| 8a | :GalleryPage → itself | `loadGallery()` with the current filter | self-call |
| 9a | :GalleryPage → Owner | refreshed gallery plus the error message | return |
| 7 | :AppRoutes → itself | `picture.pop('comment', None)`: deletes the key, so the record is back to `{id, filename, tags}`. Removing from a picture that already has no comment (a stale tab) is a harmless no-op that still returns 200. | self-call |
| 8–9 | :AppRoutes ↔ :DataStore | `save_data(records)` | call / return |
| 10 | :AppRoutes → itself | release `data_lock` | self-call |
| 11 | :AppRoutes → :GalleryPage | `200 {"success": true, "picture": {id, filename, tags}}` | return |
| 12 | :GalleryPage → itself | `galleryImages[galleryIndex] = picture`; `updateGalleryDisplay()` | self-call |
| 13 | :GalleryPage → Owner | no comment shown; **Add Comment** offered again; **Edit Comment** and **Remove Comment** hidden (AC 8) | return |

### Diagram 3: random viewer and slideshow display

| # | From → To | Message | Kind |
|---|-----------|---------|------|
| 1 | Owner → :ViewerPage | click **Give Me Random Picture**, or the slideshow timer fires | call |
| 2 | :ViewerPage → :AppRoutes | `GET /api/pictures/random?tags=<filter>&exclude_ids=<recent>` (unchanged) | call |
| 3–4 | :AppRoutes ↔ :DataStore | `load_data()` → all records | call / return |
| 5 | :AppRoutes → itself | drop trashed records, then filter on `img['tags']` only; the comment is never read here (AC 13, 14) | self-call |
| 6 | :AppRoutes → :ViewerPage | `200` with the whole record, so `comment` is included when present (unchanged code) | return |
| 7 | :ViewerPage → itself | `renderViewerComment(picture, "randomComment" / "timerComment")`: sets `details.open = false` **before** showing the new picture, then fills the body with `textContent` or hides the element | self-call |
| 8a | :ViewerPage → Owner | image, tags, and a closed `<details>` whose summary reads "Comment" (AC 11) | return |
| 9 | Owner → :ViewerPage | click the "Comment" summary | call |
| 10 | :ViewerPage → itself | the browser toggles `<details open>`; no fetch, no `save_data`, no storage of any kind (AC 12) | self-call |
| 11 | :ViewerPage → Owner | the full comment, or the collapsed summary again | return |
| 8b | :ViewerPage → Owner | image and tags; the comment element is hidden | return |
| 12 | Owner / timer → :ViewerPage | next picture: steps 2–7 run again, so step 7 closes the comment for every subsequent picture (AC 11, 12) | call |
| 13 | Owner → :ViewerPage | click **Delete This Picture** and accept `confirm(TRASH_CONFIRM)`; cancelling changes nothing (US-004) | call |
| 14 | :ViewerPage → itself | `clearViewerComment(detailsId)`: `open = false`, body `textContent = ""`, element hidden. Runs **before** the request, so every later branch starts with no comment on screen (AC 18; R10) | self-call |
| 15 | :ViewerPage → :AppRoutes | `moveToTrash(id)`: `DELETE /api/pictures/<id>` (US-004, unchanged) | call |
| 16 | :AppRoutes → :ViewerPage | `200` (moved to trash), or `404` / `409` for a stale view (US-004 AC 12) | return |
| 17 | :ViewerPage → Owner | random viewer: image and tags hidden, placeholder shown (existing behavior); slideshow: `loadTimerPicture()` shows the next picture with its own comment collapsed (steps 2–7). If no picture is left, nothing of the deleted picture's comment remains, because step 14 already cleared it (US-004 AC 20) | return |

## Design decisions shown by these diagrams

1. **The comment is an optional key on the existing record** (see the central decision). The same pattern as `trashed` in US-004 means no migration, no second file, and zero-or-one comments guaranteed by the data shape.
2. **A separate route instead of extending `PUT /tags`** (Diagram 1, step 7). Comment and tags change independently and have different rules. A dedicated `PUT /api/pictures/<id>/comment` sends only the comment, so a comment save cannot touch the tags and a tag save cannot touch the comment (AC 14, 15). The existing tag route needs no change: it already rewrites only `picture['tags']` and leaves other keys alone.
3. **Remove is its own action, not "save an empty comment"** (Diagram 2 vs. Diagram 1, 7a/9a). AC 5 requires an empty save to be rejected with a message, so empty text cannot double as "remove". A separate `DELETE` with a confirmation gives the Owner a clear, cancellable way to remove (AC 8, 9).
4. **Validation happens before the lock** (Diagram 1, step 8 before step 9). A bad request is rejected without holding `data_lock` or reading `data.json`, exactly as in US-002.
5. **Trimming happens before the length check, on both sides** (Diagram 1, steps 6 and 8). "1,000 characters" means 1,000 after trimming (story scope), so a 1,000-character comment wrapped in blank lines is accepted (AC 4, 6). The page counts code points (`[...text].length`) instead of JavaScript's `text.length`, which counts UTF-16 units and would disagree with Python's `len()` on emoji.
6. **The id and trashed state are checked inside the lock** (Diagram 1, 12a; Diagram 2, 7a). A picture trashed or permanently deleted in another tab is noticed in the same critical section as the write, so a comment save can never bring a deleted record back (AC 17, 18).
7. **A trashed picture's 409 tells the Owner it "no longer exists in the gallery"**, which satisfies AC 17's wording while staying truthful that it can be restored. On both 404 and 409 the page reloads the gallery; the existing tag editor only reloads on 404, and the comment editor deliberately does more.
8. **Collapse uses `<details>`, reset per picture** (Diagram 3, step 7). The browser provides the expand control and keyboard access for free; setting `open = false` on every render is what makes the state "not retained once another picture is displayed". Because it lives only in the DOM, a restart always shows it collapsed (AC 11, 12).
9. **No change to filtering** (Diagram 3, step 5; R6). Non-searchability is achieved by *not* adding anything, and it is protected by tests (see Traceability) rather than by new code.

## Error paths not drawn

| Situation | Behavior |
|-----------|----------|
| `data.json` is corrupt at load | `load_data()` raises `StoreError`; leaving the `with` block releases the lock; nothing is saved; `500 {"error": "data.json could not be read; nothing was changed"}`. The editor stays open with the Owner's text. |
| `save_data` fails (e.g. disk full) | `os.replace` never ran, so `data.json` is still the complete old array; `500 {"error": "data.json could not be saved; nothing was changed"}`; the editor stays open. |
| The response isn't JSON (e.g. the server is down) | `saveComment()` / `removeComment()` fall back to "The comment could not be saved." / "The comment could not be removed." and leave the stored and displayed comment as they were. |
| Request body is not JSON or `comment` is missing / not a string | `400 {"error": "A comment must be text."}`; nothing is read or written. |
| Two tabs edit the same picture's comment | The last successful Save wins, as with tags (US-002 decision 2). The story states the app is single-user and the only concurrency case is AC 17. |

## Effect on other stories' flows

| Existing flow | What happens to the comment | Code change needed |
|---------------|-----------------------------|--------------------|
| Single upload, ZIP import (US-001) | Records are created as `{id, filename, tags}` with no `comment` key, so they show "Add Comment" (AC 16). | none |
| Tag edit (US-002) | `update_picture_tags` sets only `picture['tags']`; the comment is saved back unchanged (AC 14, 15). | none |
| Move to trash (US-004) | `delete_picture` only adds `trashed: true`; the comment stays on the record. Active views no longer return the picture, so its comment is shown nowhere active (AC 18). The trash view does **not** render comments (see Open questions). | server and trash view: none (the trash view already renders only image and tags). Page: `deleteRandomPicture()` and `deleteTimerPicture()` clear the viewer comment (R10) |
| Restore (US-004) | `del picture['trashed']` returns the record exactly as before the delete, comment included. | none |
| Permanent delete (US-004) | The whole record is removed, so the comment is gone for good (AC 18). | none |
| Tag filters in gallery, random viewer, slideshow | Read `img['tags']` only; the comment cannot affect a result (AC 13, 14, 15). | none |

## Traceability

| US-005 requirement | Where it holds in the diagrams | Suggested test |
|--------------------|-------------------------------|----------------|
| AC 1 (add: exactly one comment, on that picture only) | D1 steps 7–18; step 12 changes one record | PUT on one id; other records byte-for-byte unchanged |
| AC 2 (edit replaces, still one) | D1 step 12 overwrites; central decision (one key) | PUT twice; record has one `comment` equal to the second text |
| AC 3 (survives restart) | D1 steps 13–14: written before the response | PUT, then reload `data.json` from disk |
| AC 4 (outer whitespace trimmed, inner kept) | D1 steps 6 and 8; R3 | PUT `"\n  a  \n\n b \n"` → stored `"a  \n\n b"` |
| AC 5 (empty / whitespace rejected, unchanged) | D1 7a, 9a; R4 | PUT `"   \n "` → 400, record unchanged |
| AC 6 (exactly 1,000 accepted) | D1 steps 6, 8 | PUT 1,000 chars → 200, all stored |
| AC 7 (1,001 rejected, message states limit, unchanged) | D1 7a, 9a | PUT 1,001 chars → 400 with "1,000", record unchanged |
| AC 8 (remove: no comment anywhere, Add offered again) | D2 steps 7–13 | DELETE → record has no `comment` key |
| AC 9 (cancel / abandon leaves stored comment as it was) | D1 5a; D2 3a; R1, R9; "Changes to existing page functions" | page-level: no request before Save / confirm; type a comment, click Next, come back: stored text shown, editor closed |
| AC 10 (gallery: visible without expanding) | D1 step 18; D3 intro | page-level |
| AC 11 (viewer/slideshow: collapsed by default, expand reveals, next picture collapsed) | D3 steps 7–12; R7 | page-level |
| AC 12 (collapse changes no data; not retained) | D3 step 10; R7 | page-level: no fetch on toggle |
| AC 13 (comment word does not match a filter; no comment search control) | D3 step 5; R6 | comment "zebra", no tag "zebra" → `?tags=zebra` returns nothing |
| AC 14 (comment that reads like tags leaves tags alone) | D1 step 12; decision 2 | PUT `"nature, tree"` → tags unchanged; filter unchanged |
| AC 15 (other pictures and filter results unchanged) | D1 step 12; D2 step 7 change one record | snapshot other records and filter results before/after |
| AC 16 (ZIP-imported pictures have no comment, Add offered) | central decision; Effect table | import, then record has no `comment` key |
| AC 17 (picture deleted elsewhere: rejected, gallery refreshed) | D1 12a–16a; D2 7a–9a; R5 | trash or permanently delete, then PUT → 409 / 404, `data.json` unchanged |
| AC 18 (deleted picture's comment shown in no view) | D3 steps 13–17; R10; Effect table: trash, restore, permanent delete | API: trash a commented picture → absent from `/api/pictures` and `/api/pictures/random`. Page: delete the only commented picture from the slideshow → its comment disappears at once |

## Open questions for the team

- **US-005 was written as if delete were permanent; US-004 made it a soft delete.** This design keeps the comment on a trashed record so that restore brings the picture back "exactly as it was" (US-004), and the trash view does not show comments, so AC 18 ("no longer displayed in ... any other view") holds. Confirm with the requirements owner that (a) restore should bring the comment back, and (b) the trash view should not show it.
- **The 409 message for a trashed picture.** AC 17 asks for a message "stating that the picture no longer exists". This design uses "This picture no longer exists in the gallery; it is in the trash." Is that wording acceptable, or should it match the tag editor's "This picture is in the trash."?
- **Can a comment be edited from the random viewer or slideshow?** The story says no: "add, edit in place, and remove are the only comment actions, all performed from the gallery." This design follows that; noted here because owners may ask for it.
- **Should the tag editor's 409 handling be aligned?** Today a tag save on a trashed picture shows the error but does not reload the gallery; the comment editor reloads on both 404 and 409 (decision 7). Making the tag editor do the same would be a small, separate change.
