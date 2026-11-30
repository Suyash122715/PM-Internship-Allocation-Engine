import os
import shutil

print("Current dir:", os.getcwd())
print("VIRTUAL_ENV env var:", os.environ.get("VIRTUAL_ENV"))
print("CONDA_PREFIX env var:", os.environ.get("CONDA_PREFIX"))

which_python = shutil.which("python")
print("which python:", which_python)

# Check if there is a .venv, venv, or env folder in workspace
for folder in [".venv", "venv", "env"]:
    p = os.path.join(os.getcwd(), folder)
    if os.path.exists(p):
        print(f"Found virtualenv at {p}!")
        scripts_python = os.path.join(p, "Scripts", "python.exe")
        if os.path.exists(scripts_python):
            print(f"  Python executable in venv: {scripts_python}")
            # Check packages in venv
            # ...
