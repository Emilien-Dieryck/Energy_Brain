def simple_recommendation(data):
    if not data:
        return "No data"

    avg = sum(d.power for d in data) / len(data)

    if avg < 5:
        return "Device might be idle"

    return "Usage normal"