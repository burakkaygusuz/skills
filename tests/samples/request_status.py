"""Print the HTTP status of the app at BASE_URL."""

import os
from urllib.request import urlopen

print(urlopen(os.environ["BASE_URL"]).status)
