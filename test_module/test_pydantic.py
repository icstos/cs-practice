from pydantic import BaseModel


class Person(BaseModel):
    name: str


p = Person(name="Tom")
print(p.model_dump())  # 普通dict
print(p.model_dump_json())  # json字符串
