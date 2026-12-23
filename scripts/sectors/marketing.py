"""
Marketing & Growth Skills (45 Skills)
"""

def get_marketing_skills():
    skills = []

    def add(id, name, category, icon, description, steps, best_practices):
        prompt = (
            f"You are operating under the /{id} specialized directive ({name} - Marketing & Growth / {category}).\n\n"
            f"### Objective:\n{description}\n\n"
            f"### Standard Operating Procedure:\n" +
            "\n".join(f"{i+1}. {s}" for i, s in enumerate(steps)) + "\n\n"
            f"### Best Practices & Quality Standards:\n" +
            "\n".join(f"- {bp}" for bp in best_practices) + "\n\n"
            "Execute this growth and marketing strategy with rigorous data analysis, psychological empathy, and measurable ROI."
        )
        skills.append({
            "id": id,
            "name": name,
            "command": f"/{id}",
            "sector": "Marketing & Growth",
            "category": category,
            "icon": icon,
            "description": description,
            "prompt_template": prompt
        })

    # Technical & On-Page SEO (10)
    add("seo-technical-audit", "Core Web Vitals & Technical SEO Audit", "Technical SEO", "search",
        "Performs comprehensive audits on Core Web Vitals (LCP, FID/INP, CLS), crawlability, and indexing health.",
        ["Inspect page loading speed and Largest Contentful Paint (LCP < 2.5s).", "Audit Cumulative Layout Shift (CLS < 0.1) and ensure reserved dimensions for media.", "Evaluate Interaction to Next Paint (INP < 200ms) for input responsiveness.", "Check HTTP status codes, redirect chains (301/302), and canonical URL tags."],
        ["Ensure Googlebot can render client-side JavaScript content without timeouts.", "Fix internal 404 broken links to preserve link equity."])
    add("schema-jsonld-generator", "Schema.org JSON-LD Structured Data", "Technical SEO", "code",
        "Generates rich Schema.org JSON-LD markup (SoftwareApplication, Article, Product, FAQ, Organization) for rich snippets.",
        ["Determine appropriate Schema.org entity type matching page content.", "Construct JSON-LD script tag with required attributes (@context, @type, name, offers, rating).", "Add BreadcrumbList structured data reflecting website site hierarchy.", "Validate generated markup with Google Rich Results Test API."],
        ["Embed JSON-LD directly in the document <head> or <body> without dynamic delay.", "Never fabricate false review ratings or misleading markup."])
    add("xml-sitemap-optimizer", "XML Sitemap & Robots.txt Architecture", "Technical SEO", "map",
        "Generates optimized XML sitemaps, sitemap index hierarchies, image extensions, and strict robots.txt directives.",
        ["Generate clean sitemap.xml listing canonical URLs with <lastmod> timestamps.", "Partition large sites into categorized sitemaps (posts-sitemap.xml, pages-sitemap.xml).", "Configure robots.txt disallowing private admin areas and rate-limiting aggressive crawlers.", "Submit sitemaps programmatically to Google Search Console and Bing Webmaster API."],
        ["Exclude noindex, 301 redirected, and 404 pages from XML sitemaps.", "Keep single sitemap file size under 50,000 URLs and 50MB."])
    add("canonical-url-resolver", "Canonical Tag & Duplicate Content Resolver", "Technical SEO", "link",
        "Resolves duplicate content and pagination issues by engineering strict canonical tags and parameter handling.",
        ["Analyze URL query parameters (tracking, filtering, sorting) creating duplicate URL variants.", "Inject absolute self-referencing <link rel='canonical' href='https://...'> tags.", "Implement rel='prev' and rel='next' or View-All canonical strategies for paginated series.", "Configure cross-domain canonicals for syndicated and guest blog articles."],
        ["Always use absolute URLs (with https:// and preferred www/non-www) in canonical tags.", "Ensure canonical target returns a 200 OK status code."])
    add("opengraph-social-preview", "OpenGraph & Twitter Cards Optimizer", "Technical SEO", "share-2",
        "Optimizes social preview cards (og:title, og:image, twitter:card) for high viral click-through rates.",
        ["Generate high-contrast 1200x630px social banner images matching brand aesthetic.", "Write compelling og:title (<60 chars) and og:description (<155 chars).", "Configure twitter:card summary_large_image tags and twitter:creator handle.", "Test URL preview rendering with Facebook Sharing Debugger and Twitter Card Validator."],
        ["Ensure og:image is hosted on high-availability HTTPS CDN with sub-second response.", "Use dynamic OG image generation for personalized blog titles and quotes."])
    add("semantic-heading-hierarchy", "Semantic Heading (H1-H6) Hierarchy", "Technical SEO", "type",
        "Restructures document heading outlines to ensure exact semantic hierarchy, keyword prominence, and accessibility.",
        ["Audit document to ensure exactly one primary <h1> tag containing target keyword.", "Organize sections logically into <h2> subtopics and <h3> detailed facets.", "Eliminate skipped heading levels (e.g. jumping from h2 to h4 directly).", "Incorporate long-tail search queries naturally into subheadings."],
        ["Headings must serve human readers first; avoid keyword stuffing.", "Do not use heading tags purely for visual styling; use CSS utility classes."])
    add("keyword-tfidf-enricher", "TF-IDF & Semantic Keyword Enricher", "Technical SEO", "file-text",
        "Analyzes top-ranking SERP competitor pages using TF-IDF and NLP to identify missing semantic topical entities.",
        ["Extract top 10 ranking competitor URLs for target search query.", "Calculate Term Frequency-Inverse Document Frequency (TF-IDF) across competitor corpuses.", "Identify co-occurring semantic entities, synonyms, and subtopics omitted in current copy.", "Integrate missing conceptual entities naturally into existing article sections."],
        ["Enhances topical authority and helps pages rank for hundreds of secondary long-tail keywords.", "Maintain natural editorial voice and avoid robotic repetition."])
    add("hreflang-multilingual-seo", "Hreflang Multi-Regional SEO", "Technical SEO", "globe",
        "Configures international hreflang tags (en-US, id-ID, zh-Hans, ja-JP) and x-default language targeting.",
        ["Define bidirectional hreflang link elements for every localized page variation.", "Specify x-default fallback URL for unmatched geographic locales.", "Verify reciprocal return links exist on every language variant.", "Coordinate localized sitemaps with language alternate URL entries."],
        ["Mismatched or missing return tags invalidate hreflang configuration.", "Use correct ISO 639-1 language and ISO 3166-1 country codes."])
    add("internal-link-pagerank", "Internal Link Architecture & Equity Sculpting", "Technical SEO", "git-branch",
        "Sculpts internal PageRank distribution using contextual anchor text, topic clusters, and breadcrumbs.",
        ["Map pillar content pages and supporting topic cluster cluster articles.", "Inject contextual in-content hyperlinks using descriptive, keyword-rich anchor text.", "Implement breadcrumb navigation with schema markup on all category pages.", "Audit site to ensure zero orphan pages (pages with zero inbound internal links)."],
        ["Avoid generic anchor text like 'click here' or 'read more'.", "Link from high-authority older articles to newly published content."])
    add("programmatic-seo-engine", "Programmatic SEO Template & Directory Builder", "Technical SEO", "database",
        "Builds scalable programmatic SEO directories generating thousands of long-tail landing pages from structured data.",
        ["Design relational dataset (e.g. cities, software comparisons, integration pairs).", "Create dynamic page templates with unique titles, meta descriptions, and localized statistics.", "Implement algorithmic content variance to prevent thin-content duplicate penalties.", "Generate tiered XML sitemaps and internal directory navigation indices."],
        ["Ensure every generated page provides genuine unique value (data tables, maps, reviews).", "Throttle indexing pace to avoid overloading crawl budget."])

    # High-Converting Copywriting (10)
    add("aida-sales-copywriting", "AIDA Framework High-Converting Sales Copy", "Copywriting", "edit-3",
        "Drafts persuasive landing page copy following the classic AIDA (Attention, Interest, Desire, Action) framework.",
        ["Attention: Craft an explosive, scroll-stopping headline confronting a core customer pain point.", "Interest: Elaborate on the problem with specific relatable details and surprising industry facts.", "Desire: Showcase the transformation and benefits with social proof, metrics, and risk-reversal guarantees.", "Action: Deliver an urgent, frictionless Call to Action (CTA) removing hesitation."],
        ["Focus on benefits (what the customer gains) rather than product features.", "Use active voice and energetic, concrete language."])
    add("pas-problem-agitate-solve", "PAS (Problem-Agitate-Solve) Copywriting", "Copywriting", "alert-circle",
        "Writes emotionally resonant sales copy using PAS: identifying the itch, aggravating the pain, and providing the cure.",
        ["Problem: State the user's frustrating obstacle with sharp, pinpoint clarity.", "Agitate: Intensify the cost of inaction (wasted money, lost time, emotional stress, falling behind).", "Solve: Present your product as the obvious, inevitable, and painless solution.", "Provide clear before-and-after proof points and testimonials."],
        ["Agitation must feel deeply understood, never condescending.", "Follow agitation immediately with relief and actionable resolution."])
    add("saas-value-proposition", "SaaS Hero Headline & Value Proposition", "Copywriting", "zap",
        "Synthesizes punchy SaaS hero value propositions following the formula: [What It Is] + [Target Audience] + [Key Benefit] - [Pain].",
        ["Draft 10 variant headlines testing clarity, curiosity, and bold claims.", "Formulate a supportive 2-sentence subheadline providing context and proof.", "Craft primary CTA button copy emphasizing immediate gratification ('Start Free Trial' vs 'Get 10x Faster Today').", "Include trust badges (e.g. 'No credit card required', 'Setup in 2 minutes')."],
        ["Clarity beats cleverness every single time on landing page hero sections.", "Test headlines against real prospective users to measure comprehension speed."])
    add("cold-email-outreach-seq", "B2B Cold Email Sequence (3-Step)", "Copywriting", "mail",
        "Drafts high-response 3-step B2B cold email sequences with personalized hooks, low-friction asks, and break-ups.",
        ["Email 1: Hyper-personalized observation, specific business pain point, relevant case study, and low-friction 9-word question.", "Email 2 (Day 3): Value-add follow-up sharing a relevant industry teardown or free actionable insight.", "Email 3 (Day 7): Polite break-up email with takeaway close ('Should I cross this off your radar?').", "Write 2-4 word curiosity subject lines in lowercase mimicking an internal colleague."],
        ["Keep body text under 100 words per email for effortless mobile scanning.", "Never ask for a 30-minute demo on the first touch; ask if they are open to seeing a 2-minute video."])
    add("welcome-email-onboarding", "Welcome & Activation Email Sequence", "Copywriting", "inbox",
        "Crafts a 5-day new user onboarding email drip engineered to drive product activation, Aha-moments, and retention.",
        ["Day 0: Personal welcome from the founder, setting expectations and guiding the user to their first Aha-moment.", "Day 1: Single most valuable quick-win tutorial with animated GIF demo.", "Day 2: Customer success spotlight showing how a peer achieved 3x ROI.", "Day 3: Overcoming the most common user friction point or stumbling block.", "Day 4: Invitation to join community, webinar, or book an onboarding specialist."],
        ["Focus each email on a single distinct micro-action.", "Track open rates and click-to-open ratios to continuously optimize subject lines."])
    add("cart-abandonment-copy", "Cart Abandonment Recovery Sequence", "Copywriting", "shopping-cart",
        "Drafts a 3-part automated cart recovery sequence recovering 15-25% of abandoned e-commerce purchases.",
        ["Email 1 (1 hour): Helpful service inquiry ('Did something go wrong with your order? Here is your saved cart').", "Email 2 (24 hours): Social proof overload (5-star reviews, before-and-after photos, unboxing excitement).", "Email 3 (48 hours): Scarcity and limited-time expiring incentive (10% discount or free express shipping).", "Include dynamic cart item images, total price, and 1-click checkout restoration links."],
        ["Address common checkout anxieties: return policy, warranty, and customer support contact.", "Avoid sounding aggressive; maintain an authentic helpful tone."])
    add("social-proof-testimonials", "Social Proof & Case Study Storytelling", "Copywriting", "award",
        "Transforms raw customer feedback into compelling case study stories: The Hero, The Monster, The Guide, and The Triumph.",
        ["Extract the tangible baseline metrics before product adoption (e.g. 'Spent 40 hours/week manually coding').", "Highlight the emotional and financial breakthroughs achieved after adoption.", "Structure testimonials into bite-sized pull-quotes with real customer names, avatars, and verified company badges.", "Place relevant testimonials adjacent to high-friction conversion moments (pricing tables, checkout)."],
        ["Specific numbers (e.g. '$42,500 saved in 14 days') are 10x more believable than vague praise.", "Video testimonials with captions drive 2x higher engagement."])
    add("feature-to-benefit-converter", "Feature-to-Benefit Copy Transformer", "Copywriting", "repeat",
        "Transforms dry technical product specifications into emotionally compelling customer benefits using the 'So What?' test.",
        ["List raw technical features (e.g. 'AES-256 bit end-to-end encryption').", "Ask 'So What?' -> 'Your files cannot be intercepted by third parties'.", "Ask 'So What?' again -> 'You can sleep peacefully knowing your client secrets are safe from leaks'.", "Draft benefit-driven copy leading with the emotional outcome followed by the technical proof."],
        ["Customers do not buy a 1/4-inch drill bit; they buy a 1/4-inch hole in the wall.", "Pair every technical specification with its real-world lifestyle or revenue payoff."])
    add("re-engagement-winback", "Churn Win-Back & Inactive User Campaign", "Copywriting", "refresh-cw",
        "Constructs automated re-engagement campaigns targeting users dormant for 30-90 days with compelling updates.",
        ["Segment dormant users based on previous activity history and lifetime value.", "Acknowledge absence with warm empathy and highlight top 3 major product improvements released recently.", "Offer a 14-day VIP reactivation pass or free credits to try new features.", "Include a one-click unsubscribe option to preserve email sender reputation."],
        ["Cleanse contacts who remain unresponsive after the campaign to protect deliverability.", "Ask for candid feedback on why they stepped away."])
    add("product-hunt-maker-comment", "Product Hunt Launch Story & Maker Comment", "Copywriting", "message-square",
        "Drafts a personal, captivating Product Hunt maker first comment detailing the origin story, vision, and special perk.",
        ["Share the vulnerable origin story of why you built the product and the personal frustration that sparked it.", "Highlight the 3 core superpower capabilities that make the product fundamentally different.", "Offer an exclusive launch-day community discount or extended trial.", "Engage actively with every single upvoter comment throughout the 24-hour launch window."],
        ["Authenticity and passion resonate far more on Product Hunt than corporate marketing speak.", "Prepare animated GIFs and clean demo videos showcasing actual product usage."])

    # Funnel Optimization & CRO (10)
    add("landing-page-cro-audit", "Landing Page Conversion Rate Audit", "CRO & Funnels", "trending-up",
        "Conducts a comprehensive 50-point heuristic conversion rate optimization (CRO) audit of landing pages.",
        ["Evaluate 5-second test: Can a first-time visitor understand the value proposition within 5 seconds?", "Audit visual hierarchy: Is there a singular prominent primary call-to-action button?", "Identify cognitive friction points: excessive form fields, confusing jargon, visual clutter.", "Check mobile responsiveness, font legibility, and tap target sizes."],
        ["Eliminate competing secondary buttons that dilute primary CTA clicks.", "Ensure message match between advertising campaigns and landing page headlines."])
    add("ab-testing-hypothesis-suite", "A/B Testing Statistical Hypothesis Suite", "CRO & Funnels", "sliders",
        "Formulates statistically sound A/B test hypotheses, sample size calculations, and statistical significance analysis.",
        ["State hypothesis using format: 'If we [change X], then [metric Y will increase], because [psychological reason Z]'.", "Calculate required sample size and test duration based on baseline conversion rate and MDE (Minimum Detectable Effect).", "Run A/B experiment with randomized split traffic avoiding mid-experiment peeking.", "Calculate two-tailed Z-score and p-value; declare winner only when confidence > 95%."],
        ["Never stop an A/B test early just because a temporary spike looks promising.", "Test high-impact macro changes (headlines, offers) before micro-optimizations (button color)."])
    add("lead-magnet-funnel", "High-Converting Lead Magnet Funnel", "CRO & Funnels", "download",
        "Engineers an opt-in lead generation funnel offering high-value downloadable assets (checklists, templates, tools).",
        ["Design high-perceived-value lead magnet asset (PDF checklist, Notion template, interactive calculator).", "Create dedicated minimal squeeze landing page with zero navigation links to prevent distraction.", "Implement single-field email capture form with instantaneous redirect to thank-you/delivery page.", "Deliver asset immediately via automated transactional email and on-screen download button."],
        ["The lead magnet should solve a specific, immediate problem within 15 minutes of consumption.", "Prime the new subscriber for your paid core offer on the thank-you page."])
    add("checkout-friction-reducer", "E-Commerce Checkout Friction Reducer", "CRO & Funnels", "credit-card",
        "Audits and re-engineers checkout flows to eliminate cart abandonment and boost completed transaction velocity.",
        ["Enable 1-Click Guest Checkout without requiring mandatory account creation.", "Support modern digital wallets: Apple Pay, Google Pay, and Shop Pay for instant autofill.", "Display trust badges, SSL security seals, and payment provider logos prominently.", "Provide collapsible order summary with transparent shipping fees and taxes upfront."],
        ["Hidden shipping costs revealed at the final checkout step are the #1 cause of cart abandonment.", "Reduce form inputs to absolute legal minimum; use address lookup APIs."])
    add("exit-intent-lead-capture", "Exit-Intent Dynamic Modal Engine", "CRO & Funnels", "log-out",
        "Implements desktop mouse-speed exit-intent triggers presenting targeted offers to abandoners before they bounce.",
        ["Track mouse cursor trajectory; trigger modal when cursor velocity moves rapidly towards browser address bar/close button.", "Present compelling last-chance offer: exclusive discount code, free cheat-sheet, or quick question.", "Add seamless 1-click clipboard coupon code copying.", "Set 14-day suppression cookie so returning users are not bombarded repeatedly."],
        ["Never trigger exit modals immediately after page load; enforce minimum 15-second dwell time.", "Ensure modal is easily dismissable with Esc key or clear close button."])
    add("pricing-page-psychology", "Pricing Page Conversion Psychology", "CRO & Funnels", "dollar-sign",
        "Applies behavioral economics (Decoy Effect, Price Anchoring, Charm Pricing) to maximize Average Order Value (AOV).",
        ["Position the highest-priced premium enterprise plan first or prominently to anchor value expectations.", "Introduce an intentional decoy middle tier making the target high-margin tier appear overwhelmingly attractive.", "Utilize charm pricing ($49 vs $50, $299 vs $300) to minimize perceived psychological pain of paying.", "Provide clear guidance on who each tier is best for (e.g. 'Ideal for teams of 5-20')."],
        ["Offer an unconditional 30-day money-back guarantee directly beneath the pricing table.", "Highlight annual plan savings with prominent visual tags."])
    add("onboarding-checklist-gamification", "Interactive User Onboarding Checklist", "CRO & Funnels", "check-circle",
        "Designs gamified product onboarding checklists with progress bars, unlocking rewards as users achieve core milestones.",
        ["Identify the 4 key activation events that correlate with long-term customer retention.", "Display a collapsible floating checklist with animated progress percentage bar (e.g. '60% Complete').", "Award immediate gratification badges or extra feature usage credits upon completing tasks.", "Trigger celebratory confetti animations when the checklist hits 100%."],
        ["Pre-fill the first checklist item as already completed ('Account created') to leverage the Endowed Progress Effect.", "Keep checklist under 5 total steps to prevent feeling overwhelmed."])
    add("upsell-cross-sell-engine", "Post-Purchase One-Click Upsell (OTO)", "CRO & Funnels", "arrow-up-right",
        "Engineers frictionless post-purchase one-click upsells and cross-sells executed immediately after initial transaction.",
        ["Trigger one-time upsell offer page immediately after payment authorization before the final confirmation receipt.", "Allow 1-click purchase utilizing the tokenized payment credentials from the initial order.", "Offer complementary products that enhance the core purchase (e.g. expedited onboarding, VIP access, accessories).", "Provide a prominent 'No thanks, I will pass on this one-time discount' decline link."],
        ["Never charge the customer twice without clear affirmative click consent.", "Upsell conversion rates are 5x higher when presented before receipt page."])
    add("social-proof-toast-ticker", "Live Social Proof Notification Ticker", "CRO & Funnels", "bell",
        "Implements subtle non-intrusive floating social proof toast notifications displaying recent real purchases and signups.",
        ["Query recent anonymous purchases or signups from database.", "Display discreet bottom-left toast: 'Sarah from New York purchased Pro Plan 4 minutes ago'.", "Cycle notifications at randomized 15-30 second intervals with gentle slide-in animation.", "Provide a persistent option to dismiss the notification ticker."],
        ["Never display fake or simulated purchases; use verified real transaction events only.", "Suppress notifications on mobile screens where they obstruct essential navigational controls."])
    add("referral-loop-virality", "Double-Sided Viral Referral Program", "CRO & Funnels", "users",
        "Designs double-sided viral referral programs (e.g. 'Give $20, Get $20' / 'Give 500MB, Get 500MB') maximizing organic K-factor.",
        ["Create unique shareable referral links for every registered customer.", "Incentivize both the referrer and the referee with immediate rewards.", "Add 1-click social sharing to WhatsApp, X (Twitter), LinkedIn, and Email.", "Provide a real-time dashboard displaying pending referrals, earned rewards, and milestone tiers."],
        ["Ensure viral coefficient K = (Invites per user * Conversion rate) approaches or exceeds 1.0.", "Automate reward distribution to prevent user frustration."])

    # Analytics, Tracking & Growth (8)
    add("ga4-event-taxonomy", "Google Analytics 4 Event Taxonomy", "Analytics & Tracking", "bar-chart-2",
        "Architects clean Google Analytics 4 (GA4) event measurement protocols, custom dimensions, and enhanced conversions.",
        ["Map user journey events: view_item, add_to_cart, begin_checkout, purchase, generate_lead.", "Attach custom event parameters (plan_type, billing_cycle, content_category).", "Configure Google Tag Manager (GTM) triggers and tags with consent mode v2.", "Validate event data firing and parameter accuracy in GA4 DebugView."],
        ["Adopt consistent snake_case naming conventions across all custom events.", "Avoid logging Personal Identifiable Information (PII) like email or phone in GA4 parameters."])
    add("mixpanel-product-funnels", "Mixpanel Product Analytics & Cohort Retention", "Analytics & Tracking", "pie-chart",
        "Instruments Mixpanel user event tracking, conversion funnels, and weekly cohort retention analysis.",
        ["Track core product value events with mixpanel.track() and set user profile properties.", "Build multi-step conversion funnels to pinpoint drop-off bottlenecks in the user journey.", "Construct cohort retention matrices tracking Day 1, Day 7, and Day 30 user return rates.", "Create behavioral segments to discover power-user feature usage patterns."],
        ["Call mixpanel.identify() immediately upon authentication to unify anonymous and logged-in journeys.", "Audit event tracking plan quarterly to deprecate unused events."])
    add("utm-campaign-tracking", "UTM Campaign Tracking & Attribution Engine", "Analytics & Tracking", "link-2",
        "Standardizes cross-channel UTM parameter conventions and implements first-touch and last-touch attribution models.",
        ["Define strict taxonomy for utm_source, utm_medium, utm_campaign, utm_content, and utm_term.", "Store first-touch and last-touch UTM parameters in browser cookies/localStorage.", "Pass attribution parameters through lead forms into CRM and payment processor metadata.", "Analyze channel ROI and customer acquisition cost (CAC) per marketing channel."],
        ["Enforce lowercase values in all UTM parameters to avoid fragmented reporting.", "Use link shorteners with customized branded domains for social sharing."])
    add("churn-prediction-metrics", "SaaS Churn Analysis & LTV Calculator", "Analytics & Tracking", "user-x",
        "Calculates Customer Lifetime Value (LTV), Monthly Recurring Revenue (MRR) churn, and leading indicators of customer attrition.",
        ["Calculate Gross MRR Churn Rate, Net Revenue Churn Rate, and User Logo Churn Rate.", "Derive Customer Lifetime Value: LTV = (ARPU * Gross Margin) / Churn Rate.", "Monitor LTV:CAC ratio; target healthy institutional ratio of 3:1 or higher.", "Identify leading indicators of churn (e.g. login frequency drop, unused seats) for proactive customer success outreach."],
        ["Negative Net Revenue Churn (expansion exceeding churn) is the holy grail of SaaS.", "Segment churn metrics by customer acquisition cohort and plan tier."])
    add("viral-content-repurposing", "Multi-Channel Content Repurposing Engine", "Growth Channels", "repeat",
        "Transforms a single long-form technical article or video into 10 multi-platform micro-content assets.",
        ["Extract 5 punchy actionable takeaways for a high-engagement X (Twitter) thread.", "Draft a comprehensive text carousel post for LinkedIn with slide-by-slide insights.", "Condense core thesis into a 60-second video script for YouTube Shorts / TikTok.", "Compile insights into an executive email newsletter blast with links back to the original article."],
        ["Native formatting matters: adapt style to each platform's unique culture and algorithms.", "Include strong engaging hooks within the first 3 seconds or lines."])
    add("newsletter-growth-flywheel", "Substack/Beehiiv Newsletter Growth Flywheel", "Growth Channels", "mail",
        "Designs email newsletter growth strategies with recommendation networks, referral giveaways, and lead magnets.",
        ["Configure custom branded publication domain, clean typography, and newsletter welcome email.", "Leverage native newsletter recommendation networks (Beehiiv/Substack) for mutual cross-promotion.", "Implement tiered subscriber milestones (unlock premium report at 3 referrals).", "Archive newsletters publicly on SEO-indexed web directories to drive organic search discoverability."],
        ["Maintain a consistent, predictable publishing schedule.", "Prune cold subscribers every 6 months to maintain high open rates (>45%)."])
    add("product-launch-gtm-playbook", "Go-To-Market (GTM) Product Launch Playbook", "Growth Channels", "rocket",
        "Orchestrates a synchronized multi-channel product launch across Product Hunt, Hacker News, Reddit, and X.",
        ["Phase 1 (T-14 days): Build beta waitlist, prepare high-res visual assets, and recruit community launch advocates.", "Phase 2 (Launch Day): Coordinate synchronized posts on Product Hunt, Hacker News Show HN, and relevant Subreddits.", "Phase 3 (Mid-Day): Founder live Q&A, customer testimonial social proof blitz, and product updates.", "Phase 4 (Post-Launch): Publish transparent 'Launch Retrospective & Metrics' post analyzing traffic and revenue."],
        ["Abide strictly by Hacker News and Reddit community self-promotion guidelines.", "Engage actively with every single comment with humility and gratitude."])

    # Additional Growth & Acquisition Skills (8 to complete 45)
    add("podcast-shownotes-generator", "SEO Podcast Show Notes & Timestamps", "Growth Channels", "mic",
        "Generates structured, SEO-friendly podcast show notes with chapter timestamps, guest bios, and resource links.",
        ["Extract key discussion themes and synthesize an engaging episode summary.", "Format clickable chapter timestamps (e.g. 04:12 - Why Monoliths Beat Microservices).", "Compile guest social handles, mentioned books, and linked tools.", "Generate 3 quotable soundbites formatted for social graphics."],
        ["Include targeted keywords in the episode title and summary for search discovery.", "Provide clear calls to action prompting listeners to review on Apple Podcasts."])
    add("influencer-roi-tracking", "Creator Sponsorship & Affiliate ROI Tracker", "Growth Channels", "user-check",
        "Models creator sponsorship contracts, tracking vanity discount codes, affiliate tiers, and Return on Ad Spend (ROAS).",
        ["Assign unique attribution coupon codes and UTM tracking links per creator.", "Track direct purchases, attributed revenue, and average order value (AOV).", "Calculate creator-specific ROAS: (Attributed Revenue / Sponsorship Cost).", "Establish tiered commission payouts based on volume milestones."],
        ["Enforce FTC sponsorship disclosure guidelines (#ad, #sponsored).", "Review creator audience demographics to ensure brand alignment."])
    add("interactive-quiz-funnel", "Interactive Diagnostic Quiz Funnel", "CRO & Funnels", "help-circle",
        "Builds interactive diagnostic lead-generation quizzes that categorize users into personalized solution buckets.",
        ["Design a 5-question multiple-choice diagnostic assessing user pain points.", "Assign weighted scores to answers to determine the user's archetype/tier.", "Require email submission to calculate and reveal the personalized score report.", "Recommend the exact matching product tier on the custom results page."],
        ["Interactive quizzes convert at 30-50% compared to 10% on static forms.", "Keep quiz questions snappy with progress bar feedback."])
    add("ad-copy-meta-google", "Meta & Google Ads Multi-Variant Copy", "Growth Channels", "target",
        "Generates high-CTR advertising copy variants for Meta Facebook/Instagram Ads and Google Responsive Search Ads.",
        ["Draft 5 Meta ad hooks testing curiosity, pain-point callout, social proof, and contrarian perspectives.", "Write Google Responsive Search Ads with 15 headlines (<30 chars) and 4 descriptions (<90 chars).", "Incorporate strong action-oriented verbs and dynamic keyword insertion tokens.", "Align ad copy directly with destination landing page headline."],
        ["Test emotional hooks against logic-driven hooks to determine audience preference.", "Follow platform ad policies to prevent campaign rejection."])
    add("app-store-aso-optimization", "App Store Optimization (ASO)", "Growth Channels", "smartphone",
        "Optimizes mobile app listings for Apple App Store and Google Play search ranking and conversion rates.",
        ["Select high-volume, low-competition keywords for App Title, Subtitle, and 100-character keyword field.", "Design benefit-driven screenshot sequence with bold headline captions.", "Write compelling description leading with core value proposition before the fold.", "Implement automated in-app review prompts at peak delight moments."],
        ["Keywords in the App Title carry the heaviest ranking weight on iOS.", "A/B test icon designs and screenshot color schemes."])
    add("customer-survey-nps", "Net Promoter Score (NPS) & Customer Feedback", "Analytics & Tracking", "smile",
        "Deploys automated Net Promoter Score (NPS) surveys, segmenting Promoters, Passives, and Detractors for targeted action.",
        ["Trigger survey question: 'How likely are you to recommend us to a friend on a scale of 0-10?'", "Segment respondents into Promoters (9-10), Passives (7-8), and Detractors (0-6).", "Prompt Promoters immediately for a public review on G2 or Trustpilot.", "Direct Detractors to a senior customer success manager for immediate issue resolution."],
        ["NPS = % Promoters - % Detractors; benchmark against industry standards.", "Follow up on qualitative comments to uncover hidden product defects."])
    add("press-release-syndication", "AP Style Newswire Press Release", "Growth Channels", "file-text",
        "Drafts standard Associated Press (AP) style corporate press releases for newswire syndication and journalist pickup.",
        ["Write AP style dateline, punchy factual headline, and executive summary subhead.", "Lead with the inverted pyramid: who, what, when, where, and why in the first paragraph.", "Include authentic executive and customer quote soundbites.", "Provide standardized company boilerplate and media contact details."],
        ["Journalists want newsworthy data, milestones, or industry firsts, not marketing fluff.", "Include a high-resolution media kit download link."])
    add("linkedin-carousel-slides", "LinkedIn Thought Leadership PDF Carousel", "Growth Channels", "layers",
        "Generates 8-10 slide educational LinkedIn PDF carousels breaking down complex engineering case studies.",
        ["Slide 1: High-contrast title hook calling out a surprising counter-intuitive industry fact.", "Slides 2-7: Step-by-step visual breakdowns, architecture diagrams, and lessons learned.", "Slide 8: Actionable summary recap table.", "Slide 9: Discussion question encouraging comments and connection follow."],
        ["Carousels generate 3x higher LinkedIn impressions than plain text posts.", "Keep text large (minimum 28pt) so it is legible on mobile feeds."])

    return skills
