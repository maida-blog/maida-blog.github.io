# قائمة الانتظار

كل ملف هنا مقال ينتظر يومه. المجدول اليومي (`.github/workflows/publish.yml`) ينشر ما تاريخه اليوم أو قبله، بشرط أن يكون `status: ready`.

- `status: draft` يعني لم يُكتب بعد، ولن يُنشر أبداً.
- تاريخ النشر على الصفحة هو يوم النشر الفعلي، لا `date` في الملف.
- إن فشل النشر لا يُرفع أي شيء، ويُفتح Issue باسم الفشل.
- النشر اليدوي: من تبويب Actions اختر «Publish due drafts» ثم Run workflow. أو محلياً: `python3 scripts/publish.py --slug=<slug> --force`.
