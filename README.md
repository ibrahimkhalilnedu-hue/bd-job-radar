# BD Job Radar — অটো-আপডেটিং চাকরির সার্কুলার অ্যাপ

এই প্রজেক্টটি **GitHub Actions + GitHub Pages** ব্যবহার করে সম্পূর্ণ ফ্রিতে প্রতিদিন **সকাল ৮টা ও রাত ৮টা (বাংলাদেশ সময়)** নিজে নিজে আপনার নির্বাচিত ২১টি চাকরির ওয়েবসাইট চেক করে এবং নতুন সার্কুলারগুলো মোবাইল-ফ্রেন্ডলি ওয়েব অ্যাপে আপডেট করে রাখে।

## মনিটর করা ২১টি ওয়েবসাইট

1. [BD Jobs](https://www.bdjobs.com/)
2. [All Jobs Teletalk](https://alljobs.teletalk.com.bd/jobs/government)
3. [BPSC (সরকারি কর্ম কমিশন)](https://bpsc.gov.bd/pages/notices)
4. [বাংলাদেশ ব্যাংক E-Recruitment](https://erecruitment.bb.org.bd/onlineapp/joblist.php)
5. [Smart Job](https://smartjob.portal.gov.bd/)
6. [Chakri.com](https://www.chakri.com/)
7. [Jobs BD](https://jobsbd.com/)
8. [Job.com.bd](https://job.com.bd/)
9. [Skill Jobs](https://skill.jobs/)
10. [LinkedIn Jobs](https://www.linkedin.com/jobs/)
11. [Prothom Alo Jobs](https://www.prothomalo.com/chakri)
12. [Chakrir Khobor](https://chakrirkhobor.net/)
13. [Bikroy Jobs](https://bikroy.com/jobs)
14. [Shomvob](https://shomvob.com/)
15. [NextJobz](https://nextjobz.com.bd/gov-jobs)
16. [Careerjet Bangladesh](https://www.careerjet.com.bd/)
17. [Indeed](https://www.indeed.com/)
18. [Dhaka Post (চাকরির খবর)](https://www.dhakapost.com/jobs-career)
19. [The Business Standard (Jobs)](https://www.tbsnews.net/jobs)
20. [Bangla Tribune (চাকরির খবর)](https://www.banglatribune.com/jobs)
21. [Ziggasa](https://ziggasa.com/)

> **দ্রষ্টব্য:** নিউজ পোর্টাল (Dhaka Post, TBS, Bangla Tribune), Bikroy, BPSC, AllJobs এবং বাংলাদেশ ব্যাংকের ক্ষেত্রে সরাসরি তাদের চাকরির/নোটিশ সেকশন লিংক দেওয়া হয়েছে যেন সাধারণ খবরের বদলে শুধু চাকরির সার্কুলারগুলো আসে। LinkedIn ও Indeed অনেক সময় অটোমেটেড ক্লাউড স্ক্র্যাপার ব্লক করে—সেক্ষেত্রে অ্যাপের **🌐 সোর্স** মেনু থেকে এক ক্লিকেই সাইটগুলো সরাসরি ভিজিট করা যাবে।

## ৫ মিনিটে GitHub-এ সেটআপ করার নিয়ম

### ধাপ ১: নতুন Repository তৈরি করুন
1. [GitHub](https://github.com/new)-এ লগইন করে একটি **Public** রিপোজিটরি তৈরি করুন (যেমন নাম দিন `bd-job-radar`)।
2. এই ZIP ফাইলটি আনজিপ করে ভেতরের সব ফাইল (`.github` ফোল্ডারসহ!) রিপোজিটরিতে আপলোড করুন।

### ধাপ ২: GitHub Pages চালু করুন
1. রিপোজিটরির **Settings → Pages**-এ যান।
2. **Source**-এ `Deploy from a branch`, **Branch**-এ `main` ও ফোল্ডার `/ (root)` সিলেক্ট করে **Save** দিন।
3. ১–২ মিনিট পর লাইভ লিংক তৈরি হয়ে যাবে: `https://<আপনার-ইউজারনেম>.github.io/bd-job-radar/`
4. ফোনের ব্রাউজারে লিংকটি খুলে **Add to Home Screen** চাপলে এটি মোবাইল অ্যাপের মতো হোম স্ক্রিনে বসে যাবে।

### ধাপ ৩: প্রথমবার অটো-আপডেট রান করুন
1. রিপোজিটরির **Actions** ট্যাবে গিয়ে **Daily BD Job Circular Auto-Updater → Run workflow** চাপুন।
2. ১ মিনিটের মধ্যে ২১টি সাইট চেক হয়ে `data/jobs.json` আপডেট হয়ে যাবে। এরপর থেকে প্রতিদিন সকাল ৮টা ও রাত ৮টায় নিজে নিজেই চলবে।

## ঐচ্ছিক: ফ্রি Telegram নোটিফিকেশন

GitHub রিপোজিটরির **Settings → Secrets and variables → Actions**-এ `TELEGRAM_BOT_TOKEN` ও `TELEGRAM_CHAT_ID` যোগ করলে নতুন সার্কুলার পাওয়া মাত্র ফোনে Telegram মেসেজ চলে আসবে।
