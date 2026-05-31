class LinearQueue:
    # 建立空队列
    def __init__(self):
        self.elems = []

    # 进队
    def enqueue(self, elem):
        self.elems.append(elem)

    # 出队
    def dequeue(self):
        return self.elems.pop(0)

    # 置空表
    def delete_elems(self):
        self.elems

    # 判断表空
    def isempty(self):
        return len(self.elems) == 0

    # 求表长
    def size(self):
        return len(self.elems)


class Queue:
    def __init__(self):
        self.items = []

    def isEmpty(self):
        return self.items == []

    def enqueue(self, item):
        self.items.insert(0, item)

    def dequeue(self):
        return self.items.pop()

    def size(self):
        return len(self.items)

    def __contains__(self, k):
        return k in self.items
