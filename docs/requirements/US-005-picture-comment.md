# User Stories: Art Reference Archive — Comment on a Picture

## US-005 — Add one comment to an individual picture

**Story:** As the archive owner, I want to attach one written comment to an individual picture, so that I can record the context behind saving it — why it caught my eye and what I want to practice from it — without turning those notes into tags or changing how I search for pictures.

**Acceptance Criteria**

1. Given a picture that has no comment and is displayed in the gallery, when the owner enters a comment and saves it, then that picture displays exactly one comment containing the text that was entered and no other picture gains a comment.
2. Given a picture that already has a comment, when the owner saves different comment text for that same picture, then the picture displays only the newly saved text and still has exactly one comment, with no second comment, thread, or reply created.
3. Given a comment was saved on a picture, when the application is restarted and that picture is displayed, then the same comment text is still shown.
4. Given the owner enters comment text that has spaces or blank lines before and after it, when the comment is saved, then the displayed comment has none of that outer whitespace while the spaces and line breaks inside the text are preserved exactly.
5. Given the owner enters a comment that is empty or contains only whitespace, when the save is attempted, then the save is rejected with a message stating that a comment cannot be empty and the picture's stored comment is unchanged.
6. Given the owner enters a comment of exactly 1,000 characters, when the comment is saved, then the save succeeds and all 1,000 characters are displayed.
7. Given the owner enters a comment of 1,001 characters, when the save is attempted, then the save is rejected with a message that states the 1,000-character limit and the picture's stored comment is unchanged.
8. Given a picture that has a comment, when the owner removes that comment, then the picture displays no comment in any view and offers the owner the ability to add a comment again.
9. Given the owner has started adding, editing, or removing a comment, when the owner cancels or abandons the change before saving it, then the picture's stored comment is exactly as it was before the change started.
10. Given a picture that has a comment, when that picture is displayed in the gallery, then the comment is visible without the owner performing any expand action.
11. Given a picture that has a comment, when that picture is displayed in the random viewer or in the slideshow, then the comment is collapsed by default with an expand control that reveals its full text, and advancing to another picture leaves every subsequent picture's comment collapsed again.
12. Given a picture's comment is shown collapsed or expanded in the random viewer or the slideshow, when the owner collapses or expands it, then the stored comment, that picture's tags, and every other picture's data are unchanged, and the collapse state is not retained once another picture is displayed or the application is restarted.
13. Given a picture's comment contains a word that appears in none of that picture's tags, when the owner filters the gallery, the random viewer, or the slideshow by that word, then the picture is not returned for that filter and the application offers no control for searching or filtering by comment.
14. Given the owner saves comment text that reads like tag names, when the comment is saved, then that picture's tags are unchanged, the comment text appears in no tag, and no filter returns a picture because of a word that appears only in its comment.
15. Given the archive holds more than one picture, when the owner adds, edits, or removes the comment on one of them, then every other picture's comment and tags are unchanged and every tag filter returns the same results as before.
16. Given pictures were imported from a ZIP archive, when the owner displays one of those imported pictures, then it has no comment and offers the owner the ability to add a comment.
17. Given a picture is deleted in another view or another browser tab while its comment is being edited, when the owner saves that comment, then the save is rejected with a message stating that the picture no longer exists and the gallery refreshes to show only the pictures that still exist.
18. Given a picture that has a comment, when the owner deletes that picture, then its comment is no longer displayed in the gallery, the random viewer, the slideshow, or any other view of the archive.

**Priority:** Must-have (MoSCoW)

**Related requirements:** No `REQ-###` or `UC-###` is assigned to this capability yet; this story is the origin of those IDs. Related stories: US-001 — pictures imported from a ZIP archive arrive without a comment, and this story is how the owner later records context for them. US-002 — tags remain the only searchable metadata on a picture, and a comment never becomes a tag. US-004 — deleting a picture disposes of its comment along with the picture, and the delete-elsewhere rejection here follows the stale-view behavior that story establishes.

**Assumptions / dependencies:**

- Terminology used in this story: a *comment* is a single plain-text note attached to one picture; it is not a tag, a note list, a conversation, or a revision history.
- Depends on the existing gallery (including its comment editing, which follows the same explicit Save/Cancel shape as the tag editor), random viewer, slideshow, and AND-semantics tag filtering continuing to behave as they do today, except for the display, rejection, and non-searchability behaviors stated above; no filtering semantics change is requested.
- Depends on `data.json` plus the `uploads/` folder remaining the only persistence for pictures — no new service, database, or second storage location — and on a picture record that carries no comment being treated as a picture with no comment, so the existing records, including ZIP-imported ones, load with no migration and no required new data.
- Confirmed scope: cardinality is zero or one comment per picture. Tags remain an arbitrary number per picture; a comment never coexists with, replaces, or merges into a second comment on the same picture.
- Confirmed scope: add, edit in place, and remove are the only comment actions, all performed from the gallery. Editing replaces the stored text rather than appending, so no earlier comment text is kept anywhere once a new save succeeds.
- Confirmed scope: the collapse/expand state of a comment in the random viewer and the slideshow is a view-only state. It is never saved, never influences what any view shows on load, and is discarded when another picture is displayed.
- Confirmed scope: the comment limit is 1,000 characters after trimming of outer whitespace, applied per picture, with the same limit for a new comment and for an edit.
- Depends on every rejected comment save leaving the stored comment and the stored tags exactly as they were, so no rejection leaves a picture with partial or duplicated comment data.
- *Not prescribed here — design decision:* how a comment is represented on a picture's stored record and how the collapsed-by-default behavior is achieved are left to the design artifact. This story fixes only the observable behaviors above.
- This story is solution-neutral with respect to storage: it states what the owner observes before and after a save, a restart, a delete, or a filter, and nothing about where or how the text is kept beyond the persistence dependency above.
- The application is single-user and unauthenticated, so a comment has no author, no attribution, no timestamp, and no permission rules, and no concurrent-editor conflicts are possible beyond the stale-view case in AC 17.
- **Edge cases considered:** a comment that is empty or whitespace only (AC 5); the exact length boundary — 1,000 accepted and 1,001 rejected (AC 6, AC 7); canceling or abandoning an edit before Save (AC 9); a save from a tab whose picture was deleted elsewhere (AC 17); comment text that reads like tag names or repeats a word used elsewhere as a tag (AC 13, AC 14); pictures imported from a ZIP archive that arrive with no comment (AC 16); removing the only comment on a picture, leaving it comment-free but present (AC 8); editing an existing comment repeatedly without producing a second comment (AC 2); collapse state that must not survive navigation or a restart (AC 12); a comment action that must not disturb another picture's comment or tags or change any filter result (AC 15); deleting a picture so its comment disappears from every view (AC 18).
