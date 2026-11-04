import os
from dotenv import load_dotenv

load_dotenv()
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

__version__ = '0.1.4'

