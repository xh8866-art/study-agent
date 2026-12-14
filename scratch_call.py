import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    api_key=os.environ["DATABRICKS_TOKEN"],
    base_url=os.environ["DATABRICKS_HOST"] + "/serving-endpoints",
)

resp = client.chat.completions.create(
    model=os.environ["MODEL"],
    messages=[{"role": "user", "content": "In one sentence, what is a study guide?"}],
    max_tokens=60,
)
print(resp.choices[0].message.content)
