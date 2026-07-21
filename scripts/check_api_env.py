import os
import pathlib
key=os.getenv('OPENAI_API_KEY','')
print('OPENAI_API_KEY:', 'set' if key and key not in {'你的密钥','YOUR_API_KEY'} else 'not_set_or_placeholder')
print('OPENAI_MODEL:', os.getenv('OPENAI_MODEL','gpt-4o-mini'))
print('OPENAI_BASE_URL:', os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1'))
if key:
    print('key_length:', len(key), 'prefix:', key[:7]+'...')
print('codex_cli:', 'available' if pathlib.Path('/Applications/ChatGPT.app/Contents/Resources/codex').exists() else 'not_found')
print('codex_auth:', 'available' if (pathlib.Path.home()/'.codex/auth.json').exists() else 'not_found')
