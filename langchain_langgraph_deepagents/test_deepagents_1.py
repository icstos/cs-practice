from deepagents import create_deep_agent
from langchain_openai import ChatOpenAI

model = ChatOpenAI(
    base_url="http://127.0.0.1:8080/v1",
    api_key="no-key",
)


# 定义一个简单的自定义工具，函数的 docstring 就是工具描述
def get_weather(city: str) -> str:
    """查询指定城市的天气。"""
    # 实际项目中这里会调用真实天气 API
    return f"{city} 今天晴天，气温 25°C，适合出行。"


# 创建 Agent，传入模型实例和工具列表
agent = create_deep_agent(
    model=model,
    tools=[get_weather],
    system_prompt="你是一个友好的助手，能够查询天气信息。",
)

# 调用 Agent，messages 接受 OpenAI 风格的消息格式
result = agent.invoke(
    {"messages": [{"role": "user", "content": "北京今天天气怎么样？"}]}
)

# Agent 返回的是完整的消息列表（messages），最终回复位于列表末尾，即 result["messages"][-1].content。
print(result["messages"][-1].content)
print(result["messages"])
