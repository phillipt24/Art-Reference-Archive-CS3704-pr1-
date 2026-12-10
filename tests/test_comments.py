# AI-generated tests (Claude Code, claude-opus-5-5), to be reviewed by the team.
# Prompt: "Implement US-005 (one comment per picture) from
# docs/design/us-005-comment-sequence-diagram.md and write pytest tests for its
# acceptance criteria, using a temporary data.json and uploads folder."
#
# AC 9-12 describe page behavior (cancel, collapse/expand). pytest exercises
# only the server routes, so those criteria need the manual browser check
# listed in the design's Traceability table.

import io
import json
import os
import sys
import zipfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app as app_module

PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 32


@pytest.fixture
def store(tmp_path, monkeypatch):
    uploads = tmp_path / 'uploads'
    uploads.mkdir()
    monkeypatch.setattr(app_module, 'DATA_FILE', str(tmp_path / 'data.json'))
    monkeypatch.setitem(app_module.app.config, 'UPLOAD_FOLDER', str(uploads))
    monkeypatch.setattr(app_module, 'last_allocated_id', None)
    return tmp_path


@pytest.fixture
def client(store):
    app_module.app.config['TESTING'] = True
    return app_module.app.test_client()


def write_records(store, records):
    (store / 'data.json').write_text(json.dumps(records))
    for record in records:
        (store / 'uploads' / record['filename']).write_bytes(PNG)


def read_records(store):
    return json.loads((store / 'data.json').read_text())


def record(store, picture_id):
    return next(r for r in read_records(store) if r['id'] == picture_id)


def put_comment(client, picture_id, comment):
    return client.put(f'/api/pictures/{picture_id}/comment', json={'comment': comment})


def delete_comment(client, picture_id):
    return client.delete(f'/api/pictures/{picture_id}/comment')


def ids(response):
    return sorted(p['id'] for p in response.get_json())


@pytest.fixture
def three(store):
    records = [
        {'id': 1, 'filename': '1.png', 'tags': ['nature', 'tree']},
        {'id': 2, 'filename': '2.png', 'tags': ['sky']},
        {'id': 3, 'filename': '3.png', 'tags': ['nature'], 'comment': 'Existing note'},
    ]
    write_records(store, records)
    return records


# ---------- clean_comment ----------

def test_clean_comment_trims_outer_and_keeps_inner_whitespace():
    # AC-US-005-04 - outer whitespace removed, inner spaces and line breaks kept
    assert app_module.clean_comment('\n  a  b\n\n c  \n ') == ('a  b\n\n c', None)


@pytest.mark.parametrize('value', ['', '   ', '\n\t \n'])
def test_clean_comment_rejects_empty(value):
    # AC-US-005-05 - empty or whitespace-only comment is rejected
    assert app_module.clean_comment(value) == (None, 'A comment cannot be empty.')


def test_clean_comment_limit_counts_after_trimming():
    # AC-US-005-06 - the 1,000-character limit applies after trimming
    text, error = app_module.clean_comment('  ' + 'x' * 1000 + '\n\n')
    assert error is None and len(text) == 1000


@pytest.mark.parametrize('value', [None, 42, ['a'], {'a': 1}])
def test_clean_comment_rejects_non_text(value):
    assert app_module.clean_comment(value) == (None, 'A comment must be text.')


# ---------- add / edit ----------

def test_add_comment_to_one_picture_only(client, store, three):
    # AC-US-005-01 - the picture shows exactly the entered comment; no other picture gains one
    response = put_comment(client, 1, 'Why I saved this')
    assert response.status_code == 200
    assert response.get_json()['picture']['comment'] == 'Why I saved this'
    assert record(store, 1)['comment'] == 'Why I saved this'
    assert 'comment' not in record(store, 2)
    assert record(store, 3)['comment'] == 'Existing note'


def test_edit_replaces_comment_and_keeps_exactly_one(client, store, three):
    # AC-US-005-02 - a new save replaces the text; still one comment, nothing appended
    put_comment(client, 1, 'First')
    put_comment(client, 1, 'Second')
    picture = record(store, 1)
    assert picture['comment'] == 'Second'
    assert 'First' not in json.dumps(read_records(store))
    assert list(picture.keys()) == ['id', 'filename', 'tags', 'comment']


def test_comment_persists_across_restart(client, store, three):
    # AC-US-005-03 - after a restart the same comment is still shown
    put_comment(client, 1, 'Keep me')
    restarted = app_module.app.test_client()
    pictures = restarted.get('/api/pictures').get_json()
    assert next(p for p in pictures if p['id'] == 1)['comment'] == 'Keep me'


def test_save_trims_outer_whitespace_and_keeps_inner(client, store, three):
    # AC-US-005-04 - displayed comment has no outer whitespace; inner kept exactly
    response = put_comment(client, 1, '\n\n   Rim light.\n\n  Practice   hair.  \n ')
    assert response.status_code == 200
    assert record(store, 1)['comment'] == 'Rim light.\n\n  Practice   hair.'


@pytest.mark.parametrize('value', ['', '    ', '\n \n\t'])
def test_empty_comment_rejected_and_unchanged(client, store, three, value):
    # AC-US-005-05 - empty/whitespace save rejected with a message; stored comment unchanged
    before = read_records(store)
    response = put_comment(client, 3, value)
    assert response.status_code == 400
    assert response.get_json()['error'] == 'A comment cannot be empty.'
    assert read_records(store) == before


def test_exactly_1000_characters_accepted(client, store, three):
    # AC-US-005-06 - 1,000 characters are saved and all are returned
    text = ('abcdefghij' * 100)
    assert len(text) == 1000
    response = put_comment(client, 1, text)
    assert response.status_code == 200
    assert record(store, 1)['comment'] == text


def test_1001_characters_rejected_and_unchanged(client, store, three):
    # AC-US-005-07 - 1,001 characters rejected with a message naming the limit; unchanged
    before = read_records(store)
    response = put_comment(client, 3, 'x' * 1001)
    assert response.status_code == 400
    assert '1,000' in response.get_json()['error']
    assert read_records(store) == before


def test_limit_counts_characters_not_bytes(client, store, three):
    # AC-US-005-06 - 1,000 non-ASCII characters are still within the limit
    text = 'é' * 999 + '🎨'
    response = put_comment(client, 1, text)
    assert response.status_code == 200
    assert record(store, 1)['comment'] == text


@pytest.mark.parametrize('body', [None, [], {'comment': 5}, {'text': 'x'}])
def test_malformed_body_rejected_and_unchanged(client, store, three, body):
    before = read_records(store)
    if body is None:
        response = client.put('/api/pictures/1/comment', data='not json', content_type='text/plain')
    else:
        response = client.put('/api/pictures/1/comment', json=body)
    assert response.status_code == 400
    assert read_records(store) == before


# ---------- remove ----------

def test_remove_comment_deletes_key(client, store, three):
    # AC-US-005-08 - after removal the picture has no comment in any view
    response = delete_comment(client, 3)
    assert response.status_code == 200
    assert 'comment' not in response.get_json()['picture']
    assert record(store, 3) == {'id': 3, 'filename': '3.png', 'tags': ['nature']}
    gallery = client.get('/api/pictures').get_json()
    assert 'comment' not in next(p for p in gallery if p['id'] == 3)
    random_pick = client.get('/api/pictures/random?tags=nature&exclude_ids=1').get_json()
    assert random_pick['id'] == 3 and 'comment' not in random_pick


def test_comment_can_be_added_again_after_removal(client, store, three):
    # AC-US-005-08 - the owner can add a comment again
    delete_comment(client, 3)
    assert put_comment(client, 3, 'Back again').status_code == 200
    assert record(store, 3)['comment'] == 'Back again'


def test_remove_when_no_comment_is_harmless(client, store, three):
    before = read_records(store)
    response = delete_comment(client, 1)
    assert response.status_code == 200
    assert read_records(store) == before


# ---------- display ----------

def test_comment_returned_by_gallery_and_random_viewer(client, store, three):
    # AC-US-005-10, AC-US-005-11 - the comment reaches every view that displays the picture
    gallery = client.get('/api/pictures').get_json()
    assert next(p for p in gallery if p['id'] == 3)['comment'] == 'Existing note'
    random_pick = client.get('/api/pictures/random?tags=nature&exclude_ids=1').get_json()
    assert random_pick['comment'] == 'Existing note'


# ---------- never searchable ----------

def test_comment_word_does_not_match_filters(client, store, three):
    # AC-US-005-13 - a word only in the comment returns nothing in gallery, viewer or slideshow
    put_comment(client, 1, 'zebra stripes')
    assert client.get('/api/pictures?tags=zebra').get_json() == []
    assert client.get('/api/pictures/random?tags=zebra').status_code == 404


def test_comment_that_reads_like_tags_changes_no_tags(client, store, three):
    # AC-US-005-14 - tag-like comment text leaves tags unchanged and matches no filter
    put_comment(client, 2, 'nature, tree, forest')
    assert record(store, 2)['tags'] == ['sky']
    assert ids(client.get('/api/pictures?tags=nature')) == [1, 3]
    assert client.get('/api/pictures?tags=forest').get_json() == []


def test_comment_change_leaves_other_pictures_and_filters_unchanged(client, store, three):
    # AC-US-005-15 - add, edit and remove on one picture change nothing else
    filters = ['', 'nature', 'sky', 'tree', 'nature,tree']
    before_filters = {f: ids(client.get(f'/api/pictures?tags={f}')) for f in filters}
    others_before = [r for r in read_records(store) if r['id'] != 1]

    put_comment(client, 1, 'Added')
    put_comment(client, 1, 'Edited')
    delete_comment(client, 1)

    assert [r for r in read_records(store) if r['id'] != 1] == others_before
    assert record(store, 1)['tags'] == ['nature', 'tree']
    assert {f: ids(client.get(f'/api/pictures?tags={f}')) for f in filters} == before_filters


def test_tag_edit_keeps_comment(client, store, three):
    # AC-US-005-15 - editing tags (US-002) does not disturb the comment
    client.put('/api/pictures/3/tags', json={'tags': ['sky']})
    assert record(store, 3)['comment'] == 'Existing note'


# ---------- imported pictures ----------

def test_zip_imported_pictures_have_no_comment(client, store):
    # AC-US-005-16 - pictures imported from a ZIP have no comment and can be given one
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('a.png', PNG)
    response = client.post(
        '/api/import-zip',
        data={'archive': (io.BytesIO(buffer.getvalue()), 'refs.zip')},
        content_type='multipart/form-data'
    )
    assert response.status_code == 200
    imported = read_records(store)
    assert len(imported) == 1 and 'comment' not in imported[0]
    assert put_comment(client, imported[0]['id'], 'Context').status_code == 200


# ---------- deleted elsewhere ----------

def test_save_on_trashed_picture_rejected_and_unchanged(client, store, three):
    # AC-US-005-17 - picture trashed in another tab: save rejected, nothing written
    client.delete('/api/pictures/3')
    before = read_records(store)
    response = put_comment(client, 3, 'Too late')
    assert response.status_code == 409
    assert 'no longer exists' in response.get_json()['error']
    assert read_records(store) == before
    assert 3 not in ids(client.get('/api/pictures'))


def test_save_on_permanently_deleted_picture_rejected(client, store, three):
    # AC-US-005-17 - picture permanently deleted elsewhere: rejected, nothing recreated
    client.delete('/api/pictures/3')
    client.delete('/api/trash/3')
    before = read_records(store)
    response = put_comment(client, 3, 'Too late')
    assert response.status_code == 404
    assert response.get_json()['error'] == 'This picture no longer exists.'
    assert read_records(store) == before


def test_remove_on_trashed_or_deleted_picture_rejected(client, store, three):
    # AC-US-005-17 - the same stale-view rule applies to removal
    client.delete('/api/pictures/3')
    assert delete_comment(client, 3).status_code == 409
    assert record(store, 3)['comment'] == 'Existing note'
    client.delete('/api/trash/3')
    assert delete_comment(client, 3).status_code == 404


# ---------- deleting a picture ----------

def test_trashed_picture_comment_shown_in_no_active_view(client, store, three):
    # AC-US-005-18 - once deleted, the comment is not returned by gallery, viewer or slideshow
    client.delete('/api/pictures/3')
    assert 3 not in ids(client.get('/api/pictures'))
    for _ in range(10):
        pick = client.get('/api/pictures/random').get_json()
        assert pick['id'] != 3


def test_restore_brings_comment_back(client, store, three):
    # Design decision (US-005 open question): restore returns the record exactly as before
    client.delete('/api/pictures/3')
    client.post('/api/trash/3/restore')
    assert record(store, 3)['comment'] == 'Existing note'


def test_permanent_delete_removes_comment(client, store, three):
    # AC-US-005-18 - permanent delete removes the comment with the record
    client.delete('/api/pictures/3')
    client.delete('/api/trash/3')
    assert 'Existing note' not in json.dumps(read_records(store))
