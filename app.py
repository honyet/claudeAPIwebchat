import streamlit as st
from anthropic import Anthropic
import base64

# 1. 页面配置
st.set_page_config(
    page_title="Claude Super Chat",
    page_icon="🤖",
    layout="wide"
)

st.title("✨ Claude API 全能助手 中转站模式")

# --- 从 URL 获取参数 ---
url_key = st.query_params.get("key", "")

# 2. 侧边栏：配置与上传
with st.sidebar:
    st.header("⚙️ 配置")

    # API Key 输入
    api_key = st.text_input(
        "API Key (中转站 Key)",
        value=url_key,
        type="password",
        help="你可以通过 URL ?key=你的API密钥 来自动填充"
    )

    st.divider()

    # 模型选择 (更新为 Claude 的模型池，包含你的测试模型)
    model_map = {
        "Claude Opus 4-7 (自定义/示例)": "claude-opus-4-7"
    }

    selected_label = st.selectbox(
        "选择模型", 
        list(model_map.keys()),
        index=0
    )
    model_id = model_map[selected_label]

    st.caption("ℹ️ 当前模型支持多模态视觉理解（读图），但不支持直接生成图片。")

    st.divider()

    # 文件上传组件 (过滤掉目前基础 API 不好处理的 pdf，如果需要后面可单独解析)
    st.header("📤 上传文件/图片")
    uploaded_file = st.file_uploader(
        "支持图片(png/jpg/webp)和纯文本(txt/csv)", 
        type=['png', 'jpg', 'jpeg', 'webp', 'txt', 'csv'],
        key="file_uploader"
    )

    if st.button("🗑️ 清空对话历史"):
        st.session_state.messages = []
        st.rerun()

# 3. 初始化 Session State
if "messages" not in st.session_state:
    st.session_state.messages = []

# 4. 检查 API Key
if not api_key:
    st.info("👈 请在左侧输入 API Key 开始对话。")
    st.stop()

# ==========================================
# 5. 初始化 Anthropic 客户端 (接入中转站)
# ==========================================
try:
    client = Anthropic(
        api_key=api_key,
        base_url="https://jeniya.net"
    )
except Exception as e:
    st.error(f"客户端初始化失败: {e}")
    st.stop()

# --- 辅助函数：显示内容 ---
def display_content(content_data, mime_type):
    if not content_data:
        return
    if mime_type and mime_type.startswith("image/"):
        st.image(content_data, width=400)
    elif mime_type in ['text/plain', 'text/csv']:
        st.caption(f"📎 [文本文件已附加]")
    else:
        st.caption(f"📎 [文件: {mime_type}]")

# 6. 显示历史聊天记录
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        # 1. 显示用户上传的文件
        if message.get("file_data"):
             display_content(message["file_data"], message.get("mime_type"))
        # 2. 显示文本内容
        if message.get("content"):
            st.markdown(message["content"])

# 7. 处理用户输入
if prompt := st.chat_input("输入你的问题..."):

    # 准备当前消息的 UI 数据结构
    current_msg = {
        "role": "user",
        "content": prompt,
        "file_data": None,
        "mime_type": None
    }

    if uploaded_file:
        bytes_data = uploaded_file.getvalue()
        mime_type = uploaded_file.type
        
        # 兼容处理 jpg 的 mime_type (Anthropic 严格要求 image/jpeg)
        if mime_type == "image/jpg":
            mime_type = "image/jpeg"

        current_msg["file_data"] = bytes_data
        current_msg["mime_type"] = mime_type

    # 显示用户消息 (UI)
    with st.chat_message("user"):
        if current_msg["file_data"]:
            display_content(current_msg["file_data"], current_msg["mime_type"])
        if prompt:
            st.markdown(prompt)

    # 保存用户消息到历史
    st.session_state.messages.append(current_msg)

    # 生成 AI 回复
    with st.chat_message("assistant"):
        message_placeholder = st.empty()
        full_response_text = ""

        try:
            # --- 构建 Claude API 所需的 messages 列表 ---
            anthropic_messages = []
            
            for msg in st.session_state.messages:
                role = msg["role"]
                content_blocks = []

                # 处理历史中的文件
                if msg.get("file_data") and msg.get("mime_type"):
                    mime = msg["mime_type"]
                    # 图片处理：Base64
                    if mime in ["image/jpeg", "image/png", "image/gif", "image/webp"]:
                        b64_data = base64.b64encode(msg["file_data"]).decode("utf-8")
                        content_blocks.append({
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": mime,
                                "data": b64_data
                            }
                        })
                    # 文本文件处理：直接提取文字放入 prompt
                    elif mime in ["text/plain", "text/csv"]:
                        text_data = msg["file_data"].decode("utf-8", errors="ignore")
                        content_blocks.append({
                            "type": "text",
                            "text": f"【用户上传的文件内容】:\n{text_data}\n\n"
                        })

                # 处理文字
                if msg.get("content"):
                    content_blocks.append({
                        "type": "text",
                        "text": msg["content"]
                    })

                if content_blocks:
                    anthropic_messages.append({"role": role, "content": content_blocks})

            # --- 发送请求并处理流式响应 ---
            with client.messages.stream(
                model=model_id,
                max_tokens=4096,  # Claude 推荐留足 tokens
                temperature=0.7,
                messages=anthropic_messages
            ) as stream:
                for text_chunk in stream.text_stream:
                    full_response_text += text_chunk
                    message_placeholder.markdown(full_response_text + "▌")

            # 最终刷新文本，去掉光标符号
            message_placeholder.markdown(full_response_text)

        except Exception as e:
            st.error(f"API 请求错误: {e}")
            full_response_text = f"请求发生了错误: {str(e)}"

    # 保存助手回复到历史
    st.session_state.messages.append({
        "role": "assistant", 
        "content": full_response_text,
        # 移除了生成图片的占位，因为 Claude 不生成图片
    })
