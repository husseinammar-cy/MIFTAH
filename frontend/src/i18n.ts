// Tiny dictionary i18n: keys are the English strings themselves; unknown keys fall back to English.
export type Lang = "en" | "ar";
const AR: Record<string, string> = {
  "Live Keyring": "لوحة المفاتيح الحية", "Ask for a key": "طلب صلاحية", "Approvals": "الموافقات", "Grant history": "سجل الصلاحيات",
  "Fleet & Drift": "الأجهزة والانحراف", "Catalog & Policies": "الكتالوج والسياسات", "Security Ledger": "سجل الأمان", "About": "حول المشروع",
  "Lock": "قفل", "Overview": "نظرة عامة", "Unlock": "دخول", "Username": "اسم المستخدم", "Password": "كلمة المرور",
  "Live privileges": "صلاحيات فعّالة", "Awaiting approval": "بانتظار الموافقة", "Agents online": "وكلاء متصلون", "Open drift alerts": "تنبيهات الانحراف",
  "Audit chain": "سلسلة التدقيق", "intact": "سليمة", "BROKEN": "مكسورة", "Active keys": "المفاتيح الفعّالة", "Fleet": "الأجهزة",
  "Latest security events": "آخر الأحداث الأمنية", "Requests by status": "الطلبات حسب الحالة", "Grants per day (14 days)": "الصلاحيات يومياً (14 يوماً)",
  "Request access": "طلب وصول", "Target host": "الجهاز الهدف", "Duration": "المدة", "Justification": "المبرر", "Submit request": "إرسال الطلب",
  "My requests": "طلباتي", "Cancel": "إلغاء", "Approve & sign": "موافقة وتوقيع", "Reject": "رفض", "Revoke": "سحب", "Revoke now": "سحب الآن",
  "Waiting for a decision": "بانتظار القرار", "Recently decided": "قرارات حديثة", "Nothing pending.": "لا شيء معلّق.",
  "All": "الكل", "Status": "الحالة", "Host": "الجهاز", "Search": "بحث", "Timeline": "الخط الزمني", "Close": "إغلاق",
  "Light": "فاتح", "Dark": "داكن", "Presentation mode": "وضع العرض", "Risk": "الخطورة", "low": "منخفضة", "medium": "متوسطة", "high": "عالية",
  "pending": "معلّق", "approved": "موافق عليه", "active": "فعّال", "expired": "منتهي", "revoked": "مسحوب", "rejected": "مرفوض", "failed": "فاشل",
  "Submitted": "أُرسل", "Waiting approval": "بانتظار الموافقة", "Signed": "موقّع", "Applied on host": "طُبّق على الجهاز", "Expired": "انتهى",
  "Demo quick login": "دخول سريع للعرض", "Deny by default": "الرفض افتراضياً", "Least privilege": "أقل صلاحية", "Signed grants": "صلاحيات موقّعة", "Auto‑expiry": "انتهاء تلقائي",
  "No requests yet.": "لا طلبات بعد.", "Loading…": "جارٍ التحميل…", "Not allowed": "غير مسموح", "Department": "القسم", "Confirm": "تأكيد",
  "Notifications": "الإشعارات", "Choose your maintenance specialization": "اختر نوع اختصاص الصيانة", "Pick the command": "اختر الأمر", "Users": "المستخدمون", "Departments": "الأقسام", "Hosts": "الأجهزة", "Reports": "التقارير",
};
export const translate = (lang: Lang, s: string) => (lang === "ar" ? AR[s] ?? s : s);
