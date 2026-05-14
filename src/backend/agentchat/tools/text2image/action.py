import requests
from loguru import logger
from http import HTTPStatus
from urllib.parse import urlparse, unquote
from pathlib import PurePosixPath
from uuid import uuid4

from dashscope import ImageSynthesis
from langchain.tools import tool

from agentchat.settings import app_settings
from agentchat.services.storage import storage_client

@tool(parse_docstring=True)
def text_to_image(user_prompt: str):
    """
    根据用户提供的提示词产生图片。

    Args:
        user_prompt (str): 用户的图片提示词。

    Returns:
        str: 生成的图片链接。
    """
    return _text_to_image(user_prompt)


def _text_to_image(user_prompt):
    """给用户的图片描述生成一张照片"""
    model_cfg = app_settings.multi_models.text2image
    base_url = (model_cfg.base_url or "").strip().rstrip("/")
    model_name = (model_cfg.model_name or "").strip()
    api_key = model_cfg.api_key

    # MiniMax: POST /v1/image_generation
    if "minimaxi.com" in base_url:
        endpoint = f"{base_url}/image_generation" if base_url.endswith("/v1") else f"{base_url}/v1/image_generation"
        payload = {
            "model": model_name or "image-01",
            "prompt": user_prompt,
            "response_format": "url",
            "n": 1,
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        response = requests.post(endpoint, headers=headers, json=payload, timeout=60)
        if response.status_code != 200:
            return f"MiniMax调用失败，status_code={response.status_code}, body={response.text}"
        data = response.json().get("data", {})
        image_urls = data.get("image_urls", [])
        if not image_urls:
            return f"MiniMax调用成功但未返回图片URL: {response.text}"
        result_url = image_urls[0]
        return _upload_remote_image_and_build_reply(result_url)

    # DashScope fallback
    rsp = ImageSynthesis.call(
        api_key=api_key,
        model=model_name,
        prompt=user_prompt,
        n=1,
        size='1024*1024'
    )
    if rsp.status_code != HTTPStatus.OK:
        return 'sync_call Failed, status_code: %s, code: %s, message: %s' % (rsp.status_code, rsp.code, rsp.message)

    for result in rsp.output.results:
        return _upload_remote_image_and_build_reply(result.url)

    return "文生图未返回可用结果"


def _upload_remote_image_and_build_reply(image_url: str) -> str:
    try:
        # 解析文件名，解析失败时使用随机名
        url_path = urlparse(image_url).path
        unquoted_path = unquote(url_path)
        file_name = PurePosixPath(unquoted_path).parts[-1] if unquoted_path else ""
        if not file_name:
            file_name = f"{uuid4().hex}.png"

        oss_object_name = f"text_to_image/{file_name}"
        response = requests.get(image_url, timeout=60)
        if response.status_code != 200:
            raise ValueError(f"获取图片失败，状态码: {response.status_code}")

        storage_client.upload_file(oss_object_name, response.content)
        logger.info(f"图片 {file_name} 已成功上传到对象存储")
        if app_settings.storage.mode == "minio":
            image_access_url = storage_client.sign_url_for_get(oss_object_name)
        else:
            image_access_url = f"{app_settings.storage.active.base_url}/{oss_object_name}"
        return f"您的图片已经生成完毕，图片链接为：![图片]({image_access_url})"
    except Exception as e:
        logger.error(f"处理图片 {image_url} 时出错: {str(e)}")
        raise ValueError(f"处理图片 {image_url} 时出错: {str(e)}")
