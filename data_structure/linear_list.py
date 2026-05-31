class LinearList:
    def __init__(self) -> None:
        self.elements = []

    def push(self, elem):
        self.elements.append(elem)

    def pop(self):
        return self.elements.pop()

    def top(self):

        return self.elements[0]

    def is_empty(self):
        return len(self.elements) == 0
