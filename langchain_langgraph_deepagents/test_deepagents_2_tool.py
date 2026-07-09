# 文件路径：reasoning_agent.py

import os
from deepagents import create_deep_agent
from langchain_openai import ChatOpenAI
from pprint import pprint

# DeepSeek R1：专为复杂推理设计的模型
model = ChatOpenAI(
    base_url="http://127.0.0.1:8080/v1",
    api_key="no-key",
)


# 数学计算工具示例
def calculate(expression: str) -> str:
    """对数学表达式进行安全求值，返回计算结果。"""
    try:
        print(f'运行：tool_calculate(expression="{expression}")')
        # 注意：生产环境中应使用更安全的表达式求值库
        result = eval(expression, {"__builtins__": {}}, {})
        return f"计算结果：{expression} = {result}"
    except Exception as e:
        return f"计算出错：{str(e)}"


agent = create_deep_agent(
    model=model,
    tools=[calculate],
    system_prompt="你是一位数学分析专家，善于分解复杂问题并逐步求解。",
)

result = agent.invoke(
    {
        "messages": [
            {"role": "user", "content": "计算 1 到 100 的所有奇数之和，并验证结果。"}
        ]
    }
)

print(result["messages"][-1].content)
pprint(result["messages"])
