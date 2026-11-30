import json

transcript_path = "C:/Users/suyas/.gemini/antigravity/brain/e16fe463-12ae-410f-ab71-755910eccb70/.system_generated/logs/transcript.jsonl"
with open(transcript_path, "r", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
        except Exception:
            continue
        if data.get("type") == "USER_INPUT":
            content = data.get("content", "")
            if "Final Experiment Consolidation and Model Selection Review" in content:
                print("Found Prompt! Length:", len(content))
                print(content)
                break
