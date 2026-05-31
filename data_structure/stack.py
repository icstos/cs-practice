class LinearStack:
    # 建立空栈
    def __init__(self, max_len):
        self.items = []
        self.max_len = max_len

    # 判断栈为空
    def isEmpty(self):
        return self.items == []

    # 入栈Push：在栈顶增加一个元素
    def push(self, item):
        self.items.append(item)
        if len(self.items) > self.max_len:
            print("Overflow")  # 溢出Overflow

    # 出栈Pop：在栈顶删除一个元素
    def pop(self):
        return self.items.pop()

    # 获得栈顶元素
    def peek(self):
        return self.items[-1]


class Element:
    def __init__(self, value):
        self.value = value
        self.next = None


class LinkedList:
    def __init__(self, head=None):
        self.head = head

    def append(self, new_element):
        current = self.head
        if self.head:
            while current.next:
                current = current.next
            current.next = new_element
        else:
            self.head = new_element

    def insert_first(self, new_element):
        new_element.next = self.head
        self.head = new_element

    def delete_first(self):
        if self.head:
            deleted_element = self.head
            temp = deleted_element.next
            self.head = temp
            return deleted_element
        else:
            return None


class LinkedStack(object):
    def __init__(self, top=None):
        self.ll = LinkedList(top)

    def push(self, new_element):
        self.ll.insert_first(new_element)

    def pop(self):
        return self.ll.delete_first()
