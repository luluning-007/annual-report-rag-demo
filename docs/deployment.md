# 部署说明

仓库根目录保留 Python Web 服务的最小部署文件。运行命令为 `python my_app.py`，默认监听平台提供的 `PORT`（本地默认 8765）；健康检查为 `GET /healthz`。

在免费云平台选择 Python 3.11，构建命令 `pip install -r requirements.txt`，启动命令 `python my_app.py`。如需可选 DeepSeek 回答，在平台的环境变量设置 `DEEPSEEK_API_KEY`。不要在 GitHub 文件、截图或提交记录中写入密钥。

免费实例可能休眠或重启。服务只在内存里暂存用户索引，因此重启后访客需重新上传。每份 PDF 限 8 MB，每会话最多三份索引，空闲后清除。这个部署用于公开演示，不应当作持久知识库或敏感文件处理系统。

公开演示链接须在完成匿名访问、PDF 上传、问答、引用与原页检查后再加入仓库首页。
