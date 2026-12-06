"""Agent 工具描述（供 LLM Function Calling 使用）。"""

TOOL_DESCRIPTIONS = [
    {
        "type": "function",
        "function": {
            "name": "search_knowledge",
            "description": "从知识库检索商品信息、平台政策、常见问题。当回答退换货政策、配送时间、支付方式等问题时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "要检索的问题"}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_order",
            "description": "查询订单状态、物流信息。用户问订单、发货、快递、物流时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_no": {"type": "string", "description": "订单号，可选"}
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_product",
            "description": "搜索商品、查询价格库存和促销活动。用户咨询商品、活动、优惠时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keywords": {
                        "type": "array", "items": {"type": "string"},
                        "description": "搜索关键词",
                    }
                },
                "required": ["keywords"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "refund",
            "description": "处理取消订单、退款退货申请。用户要求退款、退货、取消订单时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_no": {"type": "string", "description": "订单号，可选"}
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "transfer_human",
            "description": "转接人工客服。用户明确要求人工、或问题复杂、或情绪强烈投诉时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string", "description": "转人工原因"}
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_ticket",
            "description": "创建工单。问题无法当场解决、需要后续跟进时使用。",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "工单标题"},
                    "description": {"type": "string", "description": "问题描述"},
                    "priority": {
                        "type": "string", "enum": ["high", "normal", "low"],
                        "description": "优先级",
                    },
                },
                "required": ["title"],
            },
        },
    },
]
