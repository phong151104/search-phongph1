# Web Search Chatbot 🔍

Một chatbot thông minh sử dụng AI để tìm kiếm web và trả lời câu hỏi của bạn.

## Tính năng

- 🔍 **Tìm kiếm web thông minh**: Sử dụng SerpAPI để tìm kiếm Google
- 🤖 **AI chọn nguồn**: LLM phân tích và chọn các nguồn phù hợp nhất
- 📄 **Crawl nội dung**: Tự động crawl nội dung từ các trang web được chọn
- 💡 **Tổng hợp câu trả lời**: AI tổng hợp thông tin và trả lời chi tiết
- 📚 **Trích dẫn nguồn**: Mỗi câu trả lời đều có nguồn tham khảo

## Cài đặt

### 1. Clone hoặc tải dự án

```bash
cd "d:\search web"
```

### 2. Tạo môi trường ảo (khuyến nghị)

```bash
python -m venv venv
venv\Scripts\activate
```

### 3. Cài đặt dependencies

```bash
pip install -r requirements.txt
```

### 4. Cấu hình API Keys

Copy file `.env.example` thành `.env`:

```bash
copy .env.example .env
```

Sau đó mở file `.env` và điền API keys:

```env
SERPAPI_KEY=your_serpapi_key_here
GEMINI_API_KEY=your_gemini_api_key_here
```

**Lấy API Keys:**
- **SerpAPI**: Đăng ký tại [serpapi.com](https://serpapi.com) (có free tier)
- **Google Gemini**: Đăng ký tại [aistudio.google.com](https://aistudio.google.com) (miễn phí)

### 5. Chạy ứng dụng

```bash
streamlit run app.py
```

Ứng dụng sẽ mở tại `http://localhost:8501`

## Cấu trúc dự án

```
search web/
├── app.py              # Ứng dụng Streamlit chính
├── config.py           # Cấu hình và settings
├── search_engine.py    # Module tìm kiếm với SerpAPI
├── web_crawler.py      # Module crawl web với Crawl4AI
├── llm_processor.py    # Module xử lý LLM (OpenAI)
├── requirements.txt    # Dependencies
├── .env.example        # Template cho environment variables
├── .env                # API keys (bạn tạo từ .env.example)
└── README.md           # File này
```

## Luồng xử lý

```
Câu hỏi người dùng
        │
        ▼
┌───────────────────┐
│  1. SerpAPI       │  Tìm kiếm Google
│  (10 kết quả)     │
└───────────────────┘
        │
        ▼
┌───────────────────┐
│  2. LLM Selector  │  Chọn 3 nguồn tốt nhất
│  (OpenAI)         │
└───────────────────┘
        │
        ▼
┌───────────────────┐
│  3. Crawl4AI      │  Crawl nội dung
│  (+ fallback)     │
└───────────────────┘
        │
        ▼
┌───────────────────┐
│  4. LLM Answer    │  Tổng hợp câu trả lời
│  (OpenAI)         │
└───────────────────┘
        │
        ▼
    Câu trả lời
    + Nguồn tham khảo
```

## Cấu hình

Bạn có thể điều chỉnh các tham số trong `config.py` hoặc qua giao diện sidebar:

| Tham số | Mặc định | Mô tả |
|---------|----------|-------|
| `MAX_SEARCH_RESULTS` | 10 | Số kết quả tìm kiếm từ SerpAPI |
| `MAX_URLS_TO_CRAWL` | 3 | Số trang tối đa để crawl |
| `MAX_CONTENT_LENGTH` | 8000 | Độ dài tối đa nội dung mỗi trang |
| `GEMINI_MODEL` | gemini-2.0-flash | Model Gemini sử dụng |

## Lưu ý

1. **Chi phí API**: SerpAPI tính phí theo usage. Gemini có free tier rất rộng rãi.

2. **Rate Limiting**: SerpAPI free tier có giới hạn 100 searches/tháng.

3. **Crawl4AI**: Nếu Crawl4AI không hoạt động, ứng dụng sẽ tự động sử dụng fallback crawler với aiohttp.

4. **Độ chính xác**: Câu trả lời phụ thuộc vào chất lượng nguồn web. Luôn kiểm tra nguồn tham khảo.

## Troubleshooting

### Lỗi "Import could not be resolved"
Đảm bảo đã cài đặt tất cả dependencies:
```bash
pip install -r requirements.txt
```

### Lỗi API Key
Kiểm tra file `.env` đã được tạo và chứa API keys hợp lệ.

### Crawl4AI không hoạt động
Có thể cần cài đặt thêm playwright:
```bash
playwright install
```

### Timeout khi crawl
Tăng `CRAWL_TIMEOUT` trong `config.py` nếu cần.

## License

MIT License - Tự do sử dụng và chỉnh sửa.
