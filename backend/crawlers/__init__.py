"""爬虫模块：采集法律维权相关数据。

数据流：拉取原始数据 → 解析结构化字段 + 长文本片段 → 写入 MySQL
（law_knowledge / law_text_fragment）。不包含向量化入库逻辑。
"""
