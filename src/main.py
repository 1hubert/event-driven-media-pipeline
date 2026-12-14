import requests
from time import sleep
from google import genai
from google.genai import types

MAX_RETRY_COUNT = 3
DESIRED_STORY_COUNT = 5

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

def fetch_stories():
    top_500_stories_url = 'https://hacker-news.firebaseio.com/v0/topstories.json?print=pretty'

    top_500_stories = get_url(top_500_stories_url)
    story_count = 0
    with open('top_stories.txt', 'w') as f:
        for idx, story_id in enumerate(top_500_stories):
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
                pass

            story_linked_url = story.get('url', None)

            print(f'writing story {idx + 1} to file...')
            if story_linked_url:
                f.write(f'[{story_title}]({story_linked_url})\n')
            else:
                f.write(f'{story_title}\n')

            story_count += 1
            if story_count >= DESIRED_STORY_COUNT:
                break

def summarize_stories():
    client = genai.Client(
        vertexai=True,
        project='event-driven-media-pipeline',
        location='global'
    )

    response = client.models.generate_content(
        model='gemini-3.8-flash-tts',
        contents='Give me a cheerful greeting.',
        config=types.GenerateContentConfig(
            response_modalities=['AUDIO'],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name='Aoede'
                    )
                )
            ),
        ),
    )

    for part in response.parts:
        if part.inline_data:
            with open('greeting.wav', 'wb') as f:
                f.write(part.inline_data.data)

def main():
    # fetch_stories()
    summarize_stories()

if __name__ == '__main__':
    main()
