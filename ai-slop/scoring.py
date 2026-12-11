def calculate_results(original_text, typed_text, time_taken):
    # calculate words per minute
    typed_words = typed_text.split(" ")
    original_words = original_text.split(" ")
    minutes = time_taken / 60
    wpm = len(typed_words) / minutes

    # calculate accuracy
    correct = 0
    for i in range(len(typed_words)):
        if i < len(original_words) and typed_words[i] == original_words[i]:
            correct += 1
    accuracy = (correct / len(original_words)) * 100

    return {
        "wpm": round(wpm),
        "accuracy": round(accuracy, 2),
    }
