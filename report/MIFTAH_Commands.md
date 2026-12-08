# MIFTAH — أوامر التشغيل والاختبار
Hussein Ammar · كل الأوامر تُنفَّذ على جهاز Ubuntu/Debian بصلاحية root

---

## 1) التجهيز (مرة واحدة فقط)
```bash
sudo -i                      # الدخول كـ root
cd /path/to/MIFTAH           # ضع هنا مسار مجلد المشروع
./scripts/dev-setup.sh       # يثبّت PostgreSQL والمكتبات، يبني الواجهة، وينشئ مستخدمي Linux: omar و ali و noor و zainab
```

## 2) التشغيل (قبل كل عرض)
```bash
./scripts/demo.sh            # يشغّل كل شيء: قاعدة البيانات، البيانات التجريبية، الخادم، الـ Agent
```
بعدها افتح المتصفح على: **http://127.0.0.1:8000**
كلمة المرور لكل الحسابات: `Miftah#Demo2026`

| الحساب | الدور |
|---|---|
| omar | موظف (Web Admin) — له حساب Linux بنفس الاسم `omar` (وكذلك ali و noor و zainab) |
| sara | معتمِدة (Approver) |
| admin | مدير |
| layla | مدققة (Auditor) |

**التأكد أن كل شيء يعمل:**
```bash
curl http://127.0.0.1:8000/api/health        # يجب أن يرد: {"status":"ok"}
systemctl status miftah-agent --no-pager     # يجب أن يظهر: active (running)
```

**الإيقاف بعد العرض:**
```bash
./scripts/demo.sh stop
```

---

## 3) اختبار المستخدم omar — قبل الصلاحية
```bash
sudo -u omar sudo -n /usr/bin/id -u
# النتيجة المتوقعة:  sudo: a password is required      ← لا يملك أي صلاحية

ls /etc/sudoers.d/
# النتيجة المتوقعة: لا يوجد أي ملف يبدأ بـ miftah-
```

## 4) الطلب والموافقة (من المتصفح)
1. سجّل الدخول باسم **omar** ← صفحة **Ask for a key** ← اختر **Prove elevation (id -u)** ← اختر الجهاز ← المدة **2 دقيقة** ← اكتب السبب ← إرسال.
2. سجّل الخروج، وادخل باسم **sara** ← صفحة **Approvals** ← **Approve**.
3. انتظر 5 ثوانٍ تقريباً حتى يسحب الـ Agent التفويض.

## 5) اختبار المستخدم omar — أثناء الصلاحية
```bash
ls -l /etc/sudoers.d/miftah-*
cat /etc/sudoers.d/miftah-*
# النتيجة: سطر واحد فقط
#   omar ALL = (root) NOPASSWD: /usr/bin/id -u

sudo -u omar sudo -n /usr/bin/id -u
# النتيجة المتوقعة:  0        ← نجح الأمر بصلاحية root

sudo -u omar sudo -n -l
# يعرض القاعدة الوحيدة المسموحة له

sudo -u omar sudo -n /usr/bin/cat /etc/shadow
# النتيجة المتوقعة: رفض      ← أي أمر آخر ممنوع

sudo -u omar sudo -n /usr/bin/id
# النتيجة المتوقعة: رفض      ← حتى نفس البرنامج بوسائط مختلفة ممنوع
```

## 6) اختبار المستخدم omar — بعد انتهاء المدة (أو بعد السحب)
للسحب الفوري: ادخل باسم **sara** ← **Live Keyring** ← زر **Revoke**. أو انتظر انتهاء الدقيقتين.
```bash
ls /etc/sudoers.d/
# لم يعد ملف miftah- موجوداً

sudo -u omar sudo -n /usr/bin/id -u
# النتيجة المتوقعة:  sudo: a password is required      ← عادت الصلاحية مغلقة
```

---

## 7) أوامر إضافية مفيدة أثناء العرض
```bash
# ما الذي يطبّقه الـ Agent الآن
PYTHONPATH=/opt/miftah python3 -m miftah_agent status -c /etc/miftah/agent.json

# مشاهدة سجل الـ Agent مباشرة (APPLIED / REMOVED / REJECTED)
journalctl -u miftah-agent -f
# إن لم يكن systemd موجوداً:  tail -f /tmp/miftah-demo/agent.log

# تجربة كشف العبث (أثناء وجود صلاحية فعالة): تعديل الملف يدوياً
echo "# tampered" >> /etc/sudoers.d/miftah-*
# خلال ثوانٍ يعيد الـ Agent الملف كما كان، ويظهر تنبيه في صفحة Fleet & Drift

# العرض الكامل في الطرفية خطوة بخطوة (بديل جاهز إن تعطل المتصفح)
python3 scripts/demo_scenario.py
```

> إن لم تتغير النتيجة بعد الموافقة، انتظر بضع ثوانٍ ثم أعد الأمر. الـ Agent يتصل بالخادم كل 5 ثوانٍ.
