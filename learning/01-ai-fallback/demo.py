"""Run with Python 3. This demo sends no data and uses no API keys."""


def analyze(groq, gemini):
    for name, call in [("Groq", groq), ("Gemini", gemini)]:
        print("Trying", name)
        try:
            answer = call()
        except TimeoutError:
            print(name, "timed out")
            continue
        if answer and answer.strip():
            return answer, name
    return "AI service unavailable. Try again later.", None


def success():
    return "A red circle and a blue square."


def timeout():
    raise TimeoutError()


if __name__ == "__main__":
    for first, second in [(success, success), (timeout, success), (timeout, timeout)]:
        answer, provider = analyze(first, second)
        print("Provider:", provider)
        print("Result:", answer)
        print()
