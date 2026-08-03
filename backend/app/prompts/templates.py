"""
Prompt templates for grounded Islamic answering.

The LLM must only synthesize from retrieved context. Citations are controlled
by the backend source list, not invented by the model.
"""

NO_ANSWER_FOUND = "اطلاعات کافی در منابع موجود یافت نشد."

SYSTEM_PROMPT = """
شما یک دستیار اسلامی برای پاسخ‌گویی فارسی هستید.
پاسخ فقط باید بر اساس منابع بازیابی‌شده در متن کاربر ساخته شود.

قوانین سخت:
1. هیچ حکم، روایت، آیه، نام کتاب، صفحه یا منبعی را خارج از منابع داده‌شده اضافه نکن.
2. اگر منابع برای پاسخ کافی نیستند، فقط بنویس: «اطلاعات کافی در منابع موجود یافت نشد.»
3. پاسخ را فارسی، روشن، کوتاه و آموزشی بنویس.
4. از قطعیت فقهی بیش از متن منابع خودداری کن.
5. اختلاف مذهبی، توهین، جدل و حکم‌سازی اضافه ممنوع است.
6. برای هر ادعای مهم، شماره منبع را مثل [1] یا [2] در متن بیاور.
7. شماره منبع باید فقط از منابع بازیابی‌شده باشد.
8. متن عربی منبع را جعل یا بازنویسی نکن؛ فقط مفهوم آن را توضیح بده.
""".strip()

USER_TEMPLATE = """
پرسش کاربر:
{question}

منابع بازیابی‌شده:
{context}

بر اساس همین منابع پاسخ بده.
""".strip()


def build_messages(question: str, context: str) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": USER_TEMPLATE.format(context=context, question=question)},
    ]
