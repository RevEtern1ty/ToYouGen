def generate_script(facts: list[str]) -> str:
    """
    Generate a narrative script from a list of facts.
    """
    joined = "\n".join(facts)
    return joined