import json
from time import sleep
from hashlib import sha256

import requests
from google import genai
from google.genai import types
from pydantic import BaseModel
from google.cloud import storage

MAX_RETRY_COUNT = 3
DESIRED_STORY_COUNT = 5

BUCKET_NAME = 'event-driven-media-pipeline'
ARCHIVE_TXT_FILENAME = 'archived_story_ids.txt'

def get_archived_story_ids():
    storage_client = storage.Client()
    bucket = storage_client.bucket(BUCKET_NAME)
    blob = bucket.blob(ARCHIVE_TXT_FILENAME)


    existing_blobs_iterator = storage_client.list_blobs(
        BUCKET_NAME,
        match_glob=ARCHIVE_TXT_FILENAME
    )

    if len([x for x in existing_blobs_iterator]) == 0:
        print(f'{ARCHIVE_TXT_FILENAME} was not found. Assuming a clean state.')
        return [], 0
    else:
        with blob.open("r") as f:
            print(f'Loaded {ARCHIVE_TXT_FILENAME}')
            return (
                [int(x) for x in f.read().strip().split('\n')],
                blob.generation
            )


def get_url(url):
    try:
        # Make a GET request to the API endpoint using requests.get()
        response = requests.get(url)

        # Check if the request was successful (status code 200)
        if response.status_code == 200:
            posts = response.json()
            return posts
        else:
            print('Error:', response.status_code)
            return None
    except requests.exceptions.RequestException as e:

        # Handle any network-related errors or exceptions
        print('Error:', e)
        return None

def fetch_stories(archived_story_ids):
    top_500_stories_url = 'https://hacker-news.firebaseio.com/v0/topstories.json?print=pretty'

    top_500_stories = get_url(top_500_stories_url)

    story_count = 0
    stories_string = ''
    new_archived_ids = []
    for story_id in top_500_stories:
        if story_id in archived_story_ids or story_id in new_archived_ids:
            continue
        else:
            new_archived_ids.append(story_id)

        story_url = f'https://hacker-news.firebaseio.com/v0/item/{story_id}.json?print=pretty'

        story = get_url(story_url)
        retry_count = 0
        while not story and retry_count < MAX_RETRY_COUNT:
            retry_count += 1
            print(f'waiting 1s and retrying ({retry_count}/{MAX_RETRY_COUNT})...')
            sleep(1)
            story = get_url(story_url)

        story_title = story['title']
        if 'Ask HN: ' in story_title:
            print('HN Discussion detected, skipping to next')
            continue
        else:
            story_count += 1

        story_linked_url = story.get('url', None)

        print(f'Received story {story_count}...')
        if story_linked_url:
            stories_string += f'[{story_title}]({story_linked_url})\n'
        else:
            stories_string += f'{story_title}\n'

        if story_count >= DESIRED_STORY_COUNT:
            break

    return (
        stories_string,
        new_archived_ids
    )

def summarize_stories(stories_string):
    class Summary(BaseModel):
        story1_summary: str
        story2_summary: str
        story3_summary: str
        story4_summary: str
        story5_summary: str

    client = genai.Client(
        vertexai=True,
        project='event-driven-media-pipeline',
        location='global'
    )

    interaction = client.interactions.create(
        model='gemini-3.8-flash',
        input=f"Summarize each story from today's top HackerNews stories. One sentence per story. Stories:\n{stories_string}",
        response_format={
            'type': 'text',
            'mime_type': 'application/json',
            'schema': Summary.model_json_schema(),
        }
    )

    data = json.loads(interaction.output_text)

    with open("output.json", "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4, ensure_ascii=False)

def upload_blob_unless_exists(
    bucket_name, source_file_name, destination_blob_name
    ):
    """Uploads a file to the bucket unless it already exists."""
    # The ID of your GCS bucket
    # bucket_name = "your-bucket-name"
    # The path to your file to upload
    # source_file_name = "local/path/to/file"
    # The ID of your GCS object
    # destination_blob_name = "storage-object-name"

    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(destination_blob_name)

    # Optional: set a generation-match precondition to avoid potential race conditions
    # and data corruptions. The request to upload is aborted if the object's
    # generation number does not match your precondition. For a destination
    # object that does not yet exist, set the if_generation_match precondition to 0.
    # If the destination object already exists in your bucket, set instead a
    # generation-match precondition using its generation number.

    existing_blobs_iterator = storage_client.list_blobs(
        BUCKET_NAME,
        match_glob=destination_blob_name
    )

    if len([x for x in existing_blobs_iterator]) == 0:

        blob.upload_from_filename(source_file_name)

        print(
            f"File {source_file_name} uploaded to {destination_blob_name}."
        )
    else:
        print(
            f"File {source_file_name} already exists as {destination_blob_name}. Skipping uploading."
        )

def update_archived_story_ids(archived_ids, new_archived_ids, saved_generation):
    if new_archived_ids == []:
        print(f'Nothing to update in {ARCHIVE_TXT_FILENAME}')

    storage_client = storage.Client()
    bucket = storage_client.bucket(BUCKET_NAME)
    blob = bucket.blob(ARCHIVE_TXT_FILENAME)

    with blob.open("w", if_generation_match=saved_generation) as f:
        archived_ids_str = [str(x) for x in archived_ids + new_archived_ids]
        f.write('\n'.join(archived_ids_str))

    if saved_generation == 0:
        print(f'Created file {ARCHIVE_TXT_FILENAME}')
    else:
        print(f'Updated file {ARCHIVE_TXT_FILENAME}')

def main():
    archived_ids, saved_generation = get_archived_story_ids()
    stories, new_archived_ids = fetch_stories(archived_ids)
    summarize_stories(stories)
    stories_hash = sha256(stories.encode('utf-8')).hexdigest()
    upload_blob_unless_exists(
        bucket_name=BUCKET_NAME,
        source_file_name='./output.json',
        destination_blob_name=f'summaries/output_{stories_hash}.json'
    )

    update_archived_story_ids(
        archived_ids,
        new_archived_ids,
        saved_generation
    )

if __name__ == '__main__':
    main()
