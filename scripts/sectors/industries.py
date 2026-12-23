"""
Diverse Business & Industry Sectors (100 Skills)
Covers:
- Healthcare & BioTech (10)
- FinTech & Banking (10)
- E-Commerce & Retail (10)
- Logistics & Supply Chain (10)
- Legal, Governance & Compliance (10)
- EdTech & Education (10)
- Real Estate & PropTech (10)
- Cybersecurity & Threat Intel (10)
- Gaming & Simulation (10)
- IoT, Hardware & Cyber-Physical (10)
"""

def get_industry_skills():
    skills = []

    def add(id, name, sector, category, icon, description, steps, best_practices):
        prompt = (
            f"You are operating under the /{id} specialized directive ({name} - {sector} / {category}).\n\n"
            f"### Objective:\n{description}\n\n"
            f"### Standard Operating Procedure:\n" +
            "\n".join(f"{i+1}. {s}" for i, s in enumerate(steps)) + "\n\n"
            f"### Best Practices & Quality Standards:\n" +
            "\n".join(f"- {bp}" for bp in best_practices) + "\n\n"
            "Execute this domain-specific industry workflow with rigorous compliance, regulatory precision, and sector best practices."
        )
        skills.append({
            "id": id,
            "name": name,
            "command": f"/{id}",
            "sector": sector,
            "category": category,
            "icon": icon,
            "description": description,
            "prompt_template": prompt
        })

    # 1. Healthcare & BioTech (10)
    add("fhir-hl7-parser", "FHIR JSON & HL7 v2 Message Parser", "Healthcare & BioTech", "Clinical Informatics", "activity",
        "Parses, normalizes, and validates HL7 v2 pipe-delimited and FHIR R4 JSON clinical resources (Patient, Observation, Encounter).",
        ["Parse raw HL7 v2 segment delimiters (MSH, PID, OBR, OBX) or FHIR R4 JSON payloads.", "Extract patient identifiers, demographic fields, and clinical observation values.", "Map local laboratory observation codes to standard LOINC and SNOMED-CT vocabularies.", "Validate resource conformity against HL7 FHIR US Core Implementation Guide schemas."],
        ["Strictly anonymize or redact all direct patient identifiers (HIPAA Safe Harbor) in logs.", "Ensure semantic consistency when translating HL7 v2 messages into FHIR resources."])
    add("hipaa-compliance-audit", "HIPAA Security & Privacy Rule Audit", "Healthcare & BioTech", "Compliance", "shield-check",
        "Audits software architectures for HIPAA Security Rule compliance, encryption standards, access logs, and BAA readiness.",
        ["Verify end-to-end encryption in transit (TLS 1.3) and at rest (AES-256) for all Protected Health Information (PHI).", "Audit audit-trail logging: track every access, modification, and export of patient health records.", "Implement automatic session timeouts (15 minutes) and emergency access break-glass procedures.", "Review Business Associate Agreements (BAA) and vendor data handling safeguards."],
        ["Never store unencrypted PHI in application cache, cookies, or URL query parameters.", "Enforce role-based access control (RBAC) adhering to the Minimum Necessary standard."])
    add("dicom-medical-imaging", "DICOM Medical Imaging Metadata Extractor", "Healthcare & BioTech", "Medical Imaging", "eye",
        "Parses DICOM (Digital Imaging and Communications in Medicine) file headers, extracting imaging modalities and anonymizing metadata.",
        ["Read binary DICOM (.dcm) file tags using standard medical imaging libraries (pydicom).", "Extract patient position, slice thickness, pixel spacing, and modality (CT, MRI, X-Ray, Ultrasound).", "De-identify DICOM tags: wipe patient name, birth date, medical record number, and institution.", "Normalize pixel arrays with Rescale Slope and Intercept for Hounsfield Unit (HU) windowing."],
        ["Anonymize burned-in text pixels on ultrasound and angiography images.", "Preserve StudyInstanceUID and SeriesInstanceUID mappings under pseudo-identifiers."])
    add("clinical-trial-validator", "Clinical Trial Protocol Criteria Matcher", "Healthcare & BioTech", "Clinical Research", "file-text",
        "Evaluates patient electronic health record parameters against clinical trial inclusion and exclusion criteria.",
        ["Parse trial protocol criteria: age ranges, diagnosis ICD-10 codes, lab value thresholds, and prior therapies.", "Extract patient clinical history from structured EHR data and unstructured doctor notes.", "Evaluate boolean logic matching patient criteria without ambiguity.", "Generate an eligibility score with detailed explanation of matched and failing criteria."],
        ["Highlight contraindications and black-box drug interactions prominently.", "Log eligibility evaluation trails for clinical trial monitoring compliance."])
    add("bioinformatics-dna-parser", "Bioinformatics FASTA/FASTQ Sequence Parser", "Healthcare & BioTech", "Genomics", "cpu",
        "Parses biological nucleotide and protein sequences from FASTA/FASTQ files, computing GC-content and quality scores.",
        ["Read multi-sequence FASTA files extracting sequence headers and biological letter strings.", "Compute GC-content percentage, sequence length, and molecular weight.", "Parse FASTQ Phred quality scores (ASCII offset 33) to identify low-confidence base calls.", "Scan sequence for open reading frames (ORFs) and translate into amino acid protein strings."],
        ["Handle IUPAC degenerate nucleotide codes (R, Y, S, W, K, M, B, D, H, V, N) appropriately.", "Stream large multi-gigabyte sequence files chunk-by-chunk to avoid memory exhaustion."])
    add("medical-dosage-calculator", "Pharmacokinetics & Dosage Safety Calculator", "Healthcare & BioTech", "Pharmacy", "calculator",
        "Calculates and validates pediatric and adult pharmaceutical drug dosages based on weight, renal function, and BSA.",
        ["Extract patient age, weight (kg), serum creatinine, and height.", "Calculate Body Surface Area (BSA) using the Mosteller formula: sqrt((height * weight) / 3600).", "Compute estimated glomerular filtration rate (eGFR) using Cockcroft-Gault or CKD-EPI equations.", "Verify proposed drug dose falls strictly within clinical reference safety ranges."],
        ["Flag overdose warnings and contraindications with high-visibility alert dialogs.", "Always require pharmacist or physician manual verification before execution."])
    add("ehr-integration-pipeline", "SMART on FHIR OAuth2 App Connector", "Healthcare & BioTech", "Integration", "link",
        "Connects to Epic, Cerner, and hospital EHR systems using the SMART on FHIR authorization and launch framework.",
        ["Implement SMART on FHIR OAuth2 authorization code flow with PKCE.", "Request appropriate FHIR scopes (launch, patient/*.read, openid, fhirUser).", "Handle EHR context parameters (patient ID, encounter ID) returned in token exchange.", "Fetch live clinical resources through secure FHIR REST API calls."],
        ["Refresh expired access tokens silently using offline_access refresh tokens.", "Support both EHR launch (embedded iframe) and standalone patient launch modes."])
    add("icd10-medical-coding", "ICD-10 & SNOMED-CT Semantic Search", "Healthcare & BioTech", "Clinical Coding", "search",
        "Maps free-text clinical diagnostic descriptions into standardized ICD-10-CM and SNOMED-CT medical codes.",
        ["Tokenize clinical diagnosis descriptions and extract anatomical sites and conditions.", "Perform semantic vector similarity search against the official ICD-10-CM code directory.", "Identify specific sub-codes including 7th character extensions (initial, subsequent, sequela).", "Cross-reference mapped diagnoses against SNOMED-CT clinical terminology."],
        ["Distinguish primary admitting diagnoses from secondary comorbid conditions.", "Highlight non-specific codes that require physician clarification to prevent claim rejection."])
    add("biomedical-ner-extractor", "Biomedical Clinical Notes Named Entity Recognition", "Healthcare & BioTech", "Clinical NLP", "edit-3",
        "Extracts medical entities (symptoms, medications, dosages, frequency, anatomy) from unstructured clinical doctor notes.",
        ["Ingest raw clinical progress notes and discharge summaries.", "Run specialized biomedical NLP pipelines (scispaCy, Med7) identifying clinical entities.", "Extract drug dosage instructions (e.g. 'Metformin 500mg PO BID with meals').", "Structure extracted entities into standardized JSON health observations."],
        ["Handle clinical abbreviations and shorthand (PO, PRN, BID, QID, STAT) accurately.", "Preserve contextual negation (e.g. 'patient denies chest pain')."])
    add("lab-test-result-normalizer", "Laboratory Test Normalizer & Reference Ranges", "Healthcare & BioTech", "Laboratory", "check-circle",
        "Normalizes heterogeneous laboratory test results, units of measurement (mg/dL to mmol/L), and evaluates critical flags.",
        ["Parse incoming laboratory test results (CBC, CMP, Lipid panel).", "Standardize diverse test names to canonical LOINC identifiers.", "Convert heterogeneous units of measurement to standard SI units.", "Compare values against demographic-specific normal reference ranges; flag Panic/Critical alerts."],
        ["Trigger immediate high-priority alerts for life-threatening laboratory values (e.g. Potassium > 6.0 mEq/L).", "Preserve original raw test values and lab source alongside normalized records."])

    # 2. FinTech & Banking (10)
    add("double-entry-ledger", "Double-Entry Accounting Ledger Engine", "FinTech & Banking", "Core Banking", "book",
        "Constructs mathematically immutable double-entry bookkeeping engines ensuring debits strictly equal credits.",
        ["Define chart of accounts hierarchy (Assets, Liabilities, Equity, Revenue, Expenses).", "Structure journal transactions with multi-legged entries containing debit and credit amounts in integer cents.", "Enforce atomic transaction invariant: sum(debits) - sum(credits) == 0; reject unbalanced entries.", "Maintain running account balance ledgers with optimistic locking."],
        ["Always store currency amounts in integer minor units (cents, satoshis) to eliminate floating-point rounding errors.", "Transactions must be append-only and immutable; errors are corrected via reversal entries."])
    add("pci-dss-security-audit", "PCI-DSS Level 1 Payment Security Audit", "FinTech & Banking", "Compliance", "shield",
        "Audits cardholder data environments (CDE) against PCI-DSS v4.0 standards, tokenization, and network isolation.",
        ["Verify Primary Account Numbers (PAN) are never stored in plaintext anywhere in the application.", "Ensure card validation codes (CVV/CVC) and PINs are never stored post-authorization under any circumstances.", "Audit tokenization architecture replacing card data with irreversible secure tokens at the edge.", "Enforce multi-factor authentication (MFA) on all access to the cardholder data environment."],
        ["Mask card numbers in logs and displays: show only first 6 and last 4 digits (BIN + last 4).", "Conduct quarterly automated ASV network vulnerability scans."])
    add("kyc-aml-verifier", "KYC Identity & AML Sanctions Screener", "FinTech & Banking", "Compliance", "user-check",
        "Automates Know Your Customer (KYC) identity verification and Anti-Money Laundering (AML) sanctions screening.",
        ["Validate government ID documents (Passport, Driver License) checking MRZ checksums and holograms.", "Screen customer names against global sanctions lists (OFAC SDN, UN, EU, PEP watchlists).", "Calculate customer risk scoring profile based on country, transaction volume, and PEP status.", "Generate suspicious activity reporting (SAR) audit dossiers when matches occur."],
        ["Fuzzy-match names using Jaro-Winkler and Levenshtein distance to catch phonetic spelling variations.", "Rescreen existing customer database continuously against updated sanctions lists."])
    add("stripe-billing-engine", "Stripe Subscription & Webhook Engine", "FinTech & Banking", "Payments", "credit-card",
        "Builds resilient Stripe subscription billing engines with idempotency, webhook signature verification, and proration.",
        ["Create Stripe Customers, Subscriptions, and SetupIntents using official SDKs.", "Verify Stripe webhook cryptographic signatures (Stripe-Signature) to prevent spoofing.", "Handle subscription lifecycle events: customer.subscription.created, invoice.payment_succeeded, invoice.payment_failed.", "Implement automated dunning emails and smart retry logic for declined payments."],
        ["Always use idempotency keys on payment intent creation to prevent duplicate customer charges.", "Handle mid-cycle subscription tier upgrades with transparent proration math."])
    add("sepa-ach-wire-formatter", "SEPA XML (pain.001) & ACH NACHA Formatter", "FinTech & Banking", "Payments", "send",
        "Generates and validates ISO 20022 XML (pain.001) credit transfers and US NACHA 94-character batch payment files.",
        ["Construct ISO 20022 SEPA pain.001.001.03 XML files with IBAN and BIC validations.", "Generate US ACH NACHA formatted 94-character fixed-width batch records (PPD, CCD, WEB).", "Compute hash totals and record checksums for batch header and control lines.", "Validate IBAN numbers using MOD-97 algorithm before initiating bank transfers."],
        ["Enforce strict schema validation against ISO 20022 XSD definitions.", "Store batch generation logs for reconciliation against bank return files."])
    add("credit-scoring-model", "Credit Risk Scorecard & Probability of Default", "FinTech & Banking", "Risk Assessment", "trending-up",
        "Builds regulatory-compliant credit scoring models calculating Probability of Default (PD) and FICO-style scores.",
        ["Extract credit bureau features: payment history, credit utilization ratio, length of credit history, recent inquiries.", "Implement Weight of Evidence (WoE) transformation and Information Value (IV) feature selection.", "Train interpretable logistic regression scorecard mapping log-odds to integer credit scores (300-850).", "Calculate Loss Given Default (LGD) and Exposure at Default (EAD) to derive Expected Loss."],
        ["Avoid prohibited discriminatory factors (gender, race, marital status) to ensure Fair Lending compliance.", "Monitor Population Stability Index (PSI) to detect credit score drift over time."])
    add("fraud-detection-rules", "Real-Time Transaction Fraud Detection Engine", "FinTech & Banking", "Fraud & Security", "alert-triangle",
        "Detects fraudulent payment transactions in real time using velocity rules, device fingerprinting, and behavioral heuristics.",
        ["Calculate transaction velocity metrics (number of transactions from same card/IP in last 5 minutes).", "Flag impossible travel events (card used in London and New York within 30 minutes).", "Evaluate device fingerprinting signals (browser canvas hash, proxy/VPN detection).", "Assign a composite fraud risk score (0-100); route high-risk transactions to 3D Secure / OTP challenge."],
        ["Process fraud evaluation rules in under 50ms to prevent payment latency.", "Continuously tune decision thresholds to minimize false positive declines of legitimate customers."])
    add("exchange-rate-arbitrage", "Multi-Currency Forex Rate Engine & Hedging", "FinTech & Banking", "Forex", "dollar-sign",
        "Streams interbank foreign exchange rates, computes real-time cross-rates, and models FX forward hedging contracts.",
        ["Connect to live institutional FX feeds (Reuters, OANDA, Open Exchange Rates).", "Calculate bid-ask cross-currency rates with fee markups for multi-currency settlement.", "Model FX Forward contracts to hedge foreign currency receivables against exchange rate depreciation.", "Compute spot-forward basis points and interest rate parity spreads."],
        ["Lock in exchange rates for customer checkout sessions with a 15-minute guaranteed quote window.", "Track net open currency exposure across the treasury balance sheet."])
    add("loan-amortization-engine", "Loan Amortization & Early Payoff Simulator", "FinTech & Banking", "Lending", "calendar",
        "Computes detailed fixed and adjustable-rate loan amortization schedules with extra payment early payoff projections.",
        ["Calculate monthly Equated Monthly Installment (EMI) using standard annuity formulas.", "Break down monthly payments into principal repayment and interest charges.", "Simulate impact of recurring extra principal payments on total interest savings and shortened loan term.", "Generate annual summary statements and payoff quote statements."],
        ["Handle rounding to the nearest cent while ensuring the final payment clears balance exactly.", "Support irregular payment dates with actual/360 or actual/365 day-count conventions."])
    add("open-banking-psd2-client", "Open Banking PSD2 & Account Information API", "FinTech & Banking", "Open Banking", "globe",
        "Integrates Open Banking PSD2 / UK Open Banking APIs (Plaid, Yapily, Tink) for account aggregation and bank transfers.",
        ["Implement Open Banking OAuth2 redirect authorization flow with Strong Customer Authentication (SCA).", "Retrieve categorized bank transaction history and live account balances.", "Initiate Payment Initiation Services (PIS) direct account-to-account bank transfers.", "Manage 90-day consent re-authentication lifecycles."],
        ["Never store online banking login credentials; utilize authorized Open Banking tokens exclusively.", "Handle bank API downtime and maintenance windows gracefully with cached balances."])

    # 3. E-Commerce & Retail (10)
    add("shopify-headless-store", "Shopify Storefront GraphQL Integration", "E-Commerce & Retail", "Storefront", "shopping-bag",
        "Builds lightning-fast headless e-commerce storefronts using Shopify Storefront API, GraphQL, and Next.js.",
        ["Draft optimized GraphQL queries fetching products, collections, and variant inventory levels.", "Implement client-side shopping cart mutations (cartCreate, cartLinesAdd, cartLinesUpdate).", "Support product options (Color, Size, Material) with dynamic price and image switching.", "Redirect seamlessly to Shopify Hosted Checkout for secure payment processing."],
        ["Cache product catalog queries at the edge with stale-while-revalidate.", "Use responsive image transformations via Shopify CDN URL parameters."])
    add("dynamic-pricing-engine", "Competitor Dynamic Pricing & Demand Elasticity", "E-Commerce & Retail", "Pricing Strategy", "tag",
        "Monitors competitor product prices and automatically adjusts store catalog pricing based on demand elasticity.",
        ["Ingest competitor pricing feeds and marketplace listings.", "Define pricing rules: match competitor, undercut by $1, or maintain minimum gross margin floor.", "Estimate price elasticity of demand (percentage change in quantity / percentage change in price).", "Simulate price changes during peak shopping hours and flash sales."],
        ["Enforce hard minimum price floors to protect profitability.", "Avoid volatile price flapping by dampening rapid successive price changes."])
    add("inventory-reorder-eoq", "Inventory Safety Stock & EOQ Forecaster", "E-Commerce & Retail", "Supply Management", "archive",
        "Calculates Economic Order Quantity (EOQ), reorder points, and safety stock levels based on sales velocity and supplier lead times.",
        ["Compute average daily sales velocity and demand standard deviation.", "Calculate Safety Stock: Z * sqrt(LeadTime * DemandVariance + AvgDemand² * LeadTimeVariance).", "Determine Reorder Point: (Average Daily Sales * Lead Time Days) + Safety Stock.", "Compute Economic Order Quantity: EOQ = sqrt((2 * Demand * OrderCost) / HoldingCost)."],
        ["Flag low-stock alerts before items stock out to prevent lost sales ranking.", "Account for seasonal demand spikes (Q4 holiday rush) in safety stock buffers."])
    add("abandoned-cart-recovery", "Cart Recovery Sequence & Behavioral Timing", "E-Commerce & Retail", "Conversion Recovery", "shopping-cart",
        "Automates multi-stage cart abandonment recovery emails, SMS nudges, and dynamic discount incentives.",
        ["Capture customer email and cart state on the first checkout input blur.", "Trigger Stage 1 reminder email at 1 hour: 'Did you leave something behind?' with 1-click cart restoration link.", "Trigger Stage 2 email at 24 hours: customer social proof, reviews, and product benefits.", "Trigger Stage 3 email at 48 hours: limited-time 10% coupon code expiring in 24 hours."],
        ["Do not send discount incentives immediately; train customers to buy without coupons.", "Automatically cancel recovery sequences if the customer completes purchase."])
    add("product-recommendation-cf", "Product Recommendation & Upsell Matrix", "E-Commerce & Retail", "Personalization", "star",
        "Builds personalized e-commerce recommendation engines: Frequently Bought Together, Cross-sells, and Collaborative Filtering.",
        ["Analyze historical transaction co-occurrence using the Apriori association rule algorithm.", "Compute support, confidence, and lift metrics for product pairs.", "Display 'Frequently Bought Together' bundles on product detail pages with 1-click multi-add to cart.", "Generate post-checkout cross-sell recommendations tailored to purchased category."],
        ["Recommend accessories and consumables that genuinely complement the main product.", "Exclude recently purchased items from generic recommendation carousels."])
    add("amazon-sp-api-client", "Amazon Selling Partner API (SP-API) Connector", "E-Commerce & Retail", "Marketplace", "package",
        "Connects to Amazon SP-API for automated order synchronization, inventory feeds, and FBA fulfillment tracking.",
        ["Authenticate with Amazon LWA (Login with Amazon) OAuth2 and AWS IAM STS temporary role assumption.", "Fetch pending orders using the Orders API (v0) and update local order management systems.", "Upload inventory and price feeds using the Feeds API (2021-06-30).", "Track Fulfillment by Amazon (FBA) inbound shipment status and inventory balances."],
        ["Adhere strictly to Amazon SP-API rate limiting and burst token limits.", "Encrypt customer Personally Identifiable Information (PII) at rest to comply with Amazon data protection policies."])
    add("return-merchandise-rma", "Automated Return Merchandise (RMA) Workflow", "E-Commerce & Retail", "Logistics", "refresh-cw",
        "Automates self-service customer returns, return shipping label generation, and automated refund approvals.",
        ["Provide self-service customer returns portal where buyers select return reason and upload photos.", "Evaluate return eligibility against store policy rules (e.g. within 30 days, non-final sale items).", "Generate prepaid return shipping labels via EasyPost or ShipStation API.", "Process automatic refund or store credit upon initial carrier tracking scan."],
        ["Incentivize store credit over cash refunds by offering a 10% bonus credit.", "Track return reason analytics to flag defective product batches to suppliers."])
    add("loyalty-points-rewards", "Tiered Loyalty Points & Rewards Engine", "E-Commerce & Retail", "Retention", "award",
        "Builds customer loyalty programs with points-per-dollar earning rules, VIP tier levels, and checkout redemption.",
        ["Assign points for purchases, customer reviews, referrals, and birthdays.", "Design VIP tiers (Silver, Gold, Platinum) with escalating point multipliers and exclusive perks.", "Implement points redemption slider at checkout (e.g. 100 points = $1 discount).", "Send automated point expiration warnings to drive urgent repeat purchase sessions."],
        ["Set clear expiration rules (points expire after 12 months of inactivity).", "Prevent fraud by locking point earnings until order return window has elapsed."])
    add("product-catalog-pim", "Product Information Management (PIM) Schema", "E-Commerce & Retail", "Catalog Management", "grid",
        "Designs centralized Product Information Management (PIM) schemas supporting variants, attributes, and multi-currency.",
        ["Define hierarchical category taxonomy and attribute sets (apparel, electronics, home).", "Structure SKU variants with matrix options (Color x Size x Material).", "Manage multi-lingual product titles, descriptions, and regional marketing bullets.", "Maintain localized pricing matrices across global currencies."],
        ["Enforce master SKU uniqueness and barcode (UPC/EAN/GTIN) validation.", "Track product completion percentage to prevent publishing incomplete listings."])
    add("tax-vat-calculator", "Sales Tax & EU VAT Compliance Engine", "E-Commerce & Retail", "Tax Compliance", "file-text",
        "Calculates accurate US state/county sales tax nexus and European Union VAT digital goods rates.",
        ["Determine economic nexus thresholds (e.g. $100k revenue or 200 transactions) per US state.", "Calculate combined state, county, and municipal sales tax based on 9-digit ZIP address validation.", "Apply destination-based EU VAT rates for cross-border digital goods transactions.", "Generate tax summary reports formatted for state sales tax filings and EU VAT OSS returns."],
        ["Validate EU VAT identification numbers via the VIES automated SOAP service.", "Distinguish tax-exempt product categories (e.g. groceries, prescription drugs, educational software)."])

    # 4. Logistics, Transportation & Supply Chain (10)
    add("vrp-route-optimizer", "Vehicle Routing Problem (VRP) Solver", "Logistics & Supply Chain", "Route Planning", "map-pin",
        "Solves the Capacitated Vehicle Routing Problem with Time Windows (CVRPTW) using Clarke-Wright savings heuristics.",
        ["Define fleet vehicle capacities, driver shift limits, and customer delivery time windows.", "Construct distance and travel time matrix between distribution hubs and drop-off coordinates.", "Run Clarke-Wright savings algorithm or Google OR-Tools routing solver to optimize routes.", "Generate turn-by-turn route sequences that minimize total fleet mileage and fuel costs."],
        ["Incorporate realistic traffic congestion delays based on time of day.", "Allow driver re-routing adjustments in real time for priority on-demand pickups."])
    add("warehouse-slotting-wms", "Warehouse SKU Slotting & Pick-Path Optimizer", "Logistics & Supply Chain", "Warehousing", "layers",
        "Optimizes warehouse SKU location placement and batch picking paths using ABC velocity analysis and S-shape routing.",
        ["Classify inventory SKUs into ABC velocity tiers (Fast-moving Class A, Moderate Class B, Slow Class C).", "Slot Class A high-velocity items closest to packing stations at ergonomic waist height.", "Calculate optimal batch picking paths using S-shape or midpoint warehouse traversal algorithms.", "Group compatible order items into batch pick lists to eliminate redundant walking."],
        ["Separate heavy bulky items from fragile goods to prevent transit damage.", "Re-evaluate SKU slotting quarterly to adapt to changing product demand seasonality."])
    add("freight-bol-generator", "Standard Bill of Lading (BOL) & Manifest", "Logistics & Supply Chain", "Freight Documentation", "file",
        "Generates standardized VICS Bill of Lading (BOL) documents, master shipping manifests, and carrier dispatch orders.",
        ["Populate shipper, consignee, and third-party freight billing addresses.", "Calculate total freight piece count, gross weight, volume, and National Motor Freight Classification (NMFC) codes.", "Include DOT hazardous material declarations, UN numbers, and emergency contact details if applicable.", "Generate barcode-encoded Master BOL tracking numbers and standard carrier alpha codes (SCAC)."],
        ["Ensure driver and consignee signature blocks comply with commercial transportation law.", "Archive digital copies of signed proof of delivery (POD) receipts."])
    add("gps-fleet-geofencing", "GPS Telematics Geofencing & ETA Forecaster", "Logistics & Supply Chain", "Fleet Telematics", "navigation",
        "Processes real-time GPS vehicle telematics streams, detecting geofence entry/exit events and updating delivery ETAs.",
        ["Stream live latitude, longitude, speed, and heading coordinates from onboard vehicle trackers.", "Detect polygon geofence boundary crossings (warehouse arrival, client site departure).", "Compute dynamic Estimated Time of Arrival (ETA) adjusting for remaining distance and live traffic.", "Broadcast automated customer notifications: 'Your driver is 10 minutes away'."],
        ["Filter GPS coordinate jitter when vehicles are stationary using dead-reckoning.", "Alert dispatchers immediately if a vehicle deviates significantly from planned route corridors."])
    add("cold-chain-temp-monitor", "Cold Chain IoT Temperature & Excursion Logger", "Logistics & Supply Chain", "Pharma Logistics", "thermometer",
        "Monitors refrigerated cargo sensor streams, alerting on temperature excursions and logging compliance audit trails.",
        ["Stream continuous temperature and humidity readings from Bluetooth/cellular BLE loggers.", "Evaluate readings against product stability profiles (e.g. 2°C to 8°C cold chain range).", "Calculate Mean Kinetic Temperature (MKT) over the entire shipping duration.", "Trigger immediate driver and dispatch alerts if temperature exceeds allowable excursion thresholds."],
        ["Maintain an immutable FDA 21 CFR Part 11 compliant temperature audit log for every shipment.", "Include automatic calibration certificates for all IoT temperature probes."])
    add("container-packing-3d", "3D Container Packing & Palletization Engine", "Logistics & Supply Chain", "Packaging", "box",
        "Solves the 3D Bin Packing Problem (3D-BPP), maximizing cargo volume utilization across shipping containers and pallets.",
        ["Input carton dimensions, weights, orientation constraints (e.g. 'This Side Up'), and maximum stackability limits.", "Simulate packing into standard ISO shipping containers (20ft, 40ft High Cube) or wooden Euro/GMA pallets.", "Optimize weight distribution along the longitudinal axis to prevent vehicle tipping.", "Generate interactive 3D visual layer-by-layer loading instructions for warehouse dock workers."],
        ["Never exceed legal axle weight limits for highway transportation.", "Place heavy dense freight on the bottom and fragile light goods on top."])
    add("supply-chain-risk-graph", "Supply Chain Multi-Tier Dependency Graph", "Logistics & Supply Chain", "Risk Management", "share-2",
        "Models multi-tier supplier dependency graphs to identify single points of failure, geographic risk, and bottleneck components.",
        ["Map Tier-1 suppliers down to Tier-2 component makers and Tier-3 raw material sources in a directed graph.", "Flag single-source components that have zero qualified secondary suppliers.", "Score geopolitical, weather, and trade tariff risks across supplier manufacturing regions.", "Simulate supply disruptions to quantify revenue at risk and component lead-time impacts."],
        ["Establish qualified dual-sourcing for all critical Class-A components.", "Maintain visibility into supplier factory locations rather than just corporate headquarters."])
    add("customs-hs-code-classifier", "Harmonized System (HS) Tariff Code Classifier", "Logistics & Supply Chain", "Customs & Trade", "globe",
        "Classifies international freight commercial items into correct 6-digit to 10-digit Harmonized Tariff Schedule (HTS) codes.",
        ["Analyze product material composition, primary intended use, and manufacturing processing state.", "Navigate World Customs Organization (WCO) chapters, headings, subheadings, and legal notes.", "Identify exact 6-digit international HS code and localized 10-digit tariff classification.", "Calculate estimated import duty rates and customs excise taxes."],
        ["Incorrect HS classification can lead to severe customs fines and cargo impoundment.", "Document technical justification notes supporting chosen tariff classifications."])
    add("last-mile-dispatch-planner", "Last-Mile Delivery Dispatch & Slot Booking", "Logistics & Supply Chain", "Last-Mile Delivery", "truck",
        "Optimizes last-mile delivery slot booking, driver capacity allocation, and on-demand delivery dispatching.",
        ["Offer customers dynamic 2-hour delivery windows based on route density.", "Balance driver workload and parcel volume across urban delivery zones.", "Dispatch on-demand orders to the nearest available driver using proximity algorithms.", "Handle customer delivery re-scheduling and safe-place delivery photo verification."],
        ["Group deliveries within the same high-rise building or street to slash delivery time.", "Collect customer delivery feedback immediately upon completion."])
    add("carrier-rate-comparer", "Multi-Carrier Shipping Rate Comparison API", "Logistics & Supply Chain", "Shipping", "dollar-sign",
        "Queries and compares real-time negotiated shipping rates across major carriers (FedEx, UPS, DHL, USPS, regional couriers).",
        ["Package parcel dimensions, weight, origin, and destination postal codes.", "Query carrier rate endpoints simultaneously with timeout failover.", "Compare service levels: Ground vs 2-Day Air vs Overnight with guaranteed delivery dates.", "Select the most cost-effective carrier meeting the delivery deadline SLA."],
        ["Factor in dimensional weight (DIM weight) divisor rules across carriers.", "Audit carrier invoices automatically for late deliveries to claim refund credits."])

    # 5. Legal, Governance & Compliance (10)
    add("gdpr-ccpa-privacy-scanner", "GDPR & CCPA Privacy Compliance Scanner", "Legal & Compliance", "Data Privacy", "shield",
        "Scans databases and codebases for unencrypted PII, audits cookie consent compliance, and automates data erasure (RTBF).",
        ["Scan databases and file stores for Personal Identifiable Information (emails, SSNs, credit cards, IP addresses).", "Verify explicit opt-in consent mechanisms before firing non-essential tracking cookies.", "Implement automated Data Subject Access Request (DSAR) export scripts generating JSON archives.", "Execute Right-to-be-Forgotten (RTBF) cascading erasure across relational tables."],
        ["Maintain a comprehensive Article 30 Record of Processing Activities (ROPA).", "Sign Data Processing Addendums (DPA) with all third-party sub-processors."])
    add("terms-of-service-generator", "SaaS Terms of Service & EULA Generator", "Legal & Compliance", "Contracts", "file-text",
        "Generates customized SaaS Terms of Service, Acceptable Use Policies (AUP), and End User License Agreements.",
        ["Draft clear definitions of user accounts, subscription billing cycles, and automatic renewal terms.", "Include comprehensive limitation of liability, warranty disclaimer, and indemnification clauses.", "Specify acceptable use restrictions: no scraping, reverse engineering, or platform abuse.", "Define governing law, jurisdiction, and mandatory binding arbitration procedures."],
        ["Ensure terms are presented with clear affirmative clickwrap consent at signup.", "Notify users with reasonable advance notice before terms modifications take effect."])
    add("contract-clause-analyzer", "Legal Contract Risk & Clause Analyzer", "Legal & Compliance", "Contracts", "search",
        "Analyzes commercial contracts, flagging aggressive indemnity clauses, non-standard liability caps, and termination penalties.",
        ["Ingest contract text (NDA, Master Services Agreement, Vendor Contract).", "Identify key legal clauses: Limitation of Liability, Indemnification, Termination for Convenience, IP Ownership.", "Flag deviation from company standard positions (e.g. unlimited liability or broad indemnities).", "Generate a structured contract risk matrix with suggested redline revisions."],
        ["Look for subtle evergreen auto-renewal traps with tight cancellation notice windows.", "Always recommend formal review by licensed legal counsel before execution."])
    add("oss-license-compliance", "Open-Source License Compliance Scanner", "Legal & Compliance", "Intellectual Property", "code",
        "Scans project software dependencies for copyleft license contagion risks (GPL, AGPL) and generates SBOM notices.",
        ["Extract licenses for all direct and transitive dependencies (npm, pip, cargo, go.mod).", "Flag copyleft licenses (GPLv3, AGPLv3) that could legally compel source code disclosure of proprietary code.", "Generate comprehensive third-party open-source attribution notices file.", "Produce Software Bill of Materials (SBOM) in SPDX and CycloneDX standard formats."],
        ["Permissive licenses (MIT, Apache 2.0, BSD) are safe for commercial proprietary distribution.", "Automate license compliance checks inside CI/CD pull request workflows."])
    add("nda-agreement-generator", "Mutual & Unilateral NDA Generator", "Legal & Compliance", "Contracts", "lock",
        "Generates customized Non-Disclosure Agreements (NDA) protecting trade secrets, proprietary code, and business discussions.",
        ["Define scope of Confidential Information (technical data, business plans, customer lists).", "Set standard confidentiality duration (typically 2 to 5 years, trade secrets perpetual).", "Specify permitted disclosures (court orders, essential employees and legal advisors).", "Include standard remedies clause recognizing irreparable harm and injunctive relief."],
        ["Distinguish between mutual (both parties sharing) and unilateral (one-way disclosure) agreements.", "Ensure clear protocols for the return or certified destruction of confidential materials upon termination."])
    add("cookie-consent-manager", "GDPR ePrivacy Cookie Consent Script", "Legal & Compliance", "Data Privacy", "settings",
        "Builds a lightweight, compliant cookie consent banner with granular categorization (Essential, Analytics, Marketing).",
        ["Block all marketing and tracking scripts from loading until explicit affirmative user consent is granted.", "Provide clear granular toggle switches for Analytics, Preferences, and Marketing cookies.", "Give equal visual prominence to 'Accept All' and 'Reject All' buttons (no dark patterns).", "Store consent proof timestamps and user preferences in an accessible cookie."],
        ["Never use pre-ticked checkboxes or manipulative dark pattern UI.", "Allow users to effortlessly change or withdraw their cookie consent at any time."])
    add("audit-trail-event-logger", "Cryptographic Compliance Audit Trail", "Legal & Compliance", "Auditing", "archive",
        "Builds tamper-evident, append-only compliance audit logs using cryptographic SHA-256 hash chaining.",
        ["Record event details: Actor ID, Action Performed, Target Resource, IP Address, Timestamp, and Outcome.", "Compute cryptographic hash of current log entry linked to the previous log entry's hash (hash chain).", "Store audit logs in write-once-read-many (WORM) cloud storage buckets.", "Verify audit trail integrity periodically; flag any detected record tampering immediately."],
        ["Audit logs must be strictly read-only; prevent modification even by superadmin users.", "Retain compliance logs for the statutory duration required by industry regulations."])
    add("soc2-type2-readiness", "SOC 2 Type II Security Controls Audit", "Legal & Compliance", "Auditing", "check-circle",
        "Audits organization and infrastructure controls against AICPA SOC 2 Trust Services Criteria (Security, Availability, Confidentiality).",
        ["Audit identity management: enforce MFA, single sign-on (SSO), and quarterly access reviews.", "Verify continuous vulnerability scanning and annual third-party penetration testing.", "Review incident response runbooks and business continuity / disaster recovery (BCDR) tests.", "Gather automated evidence of employee background checks and security awareness training."],
        ["SOC 2 Type II requires demonstrating consistent control operation over an extended observation period (6-12 months).", "Use automated compliance tools (Vanta, Drata) to collect real-time cloud evidence."])
    add("ip-trademark-watch", "Trademark Conflict & Brand Squatting Scanner", "Legal & Compliance", "Intellectual Property", "search",
        "Scans trademark registries and domain name systems for infringing brand usage and cybersquatting.",
        ["Query USPTO TESS and WIPO Madrid Monitor for phonetically identical or confusingly similar trademarks.", "Scan newly registered domain names and common typo-squats (.com, .net, .ai, .io).", "Monitor major app stores and social media platforms for unauthorized brand impersonation.", "Draft formal Cease and Desist (C&D) demand letters and UDRP domain dispute complaints."],
        ["Register primary trademarks across relevant Nice classification categories early.", "Protect brand reputation by locking down defensive domain typo-squats."])
    add("data-retention-policy", "Automated Data Retention & Purge Scheduler", "Legal & Compliance", "Data Privacy", "trash-2",
        "Enforces corporate data retention policies by automatically archiving or purging expired records.",
        ["Categorize database entities by statutory retention requirements (e.g. invoices 7 years, logs 90 days).", "Implement automated daily batch purge jobs identifying records past their retention expiration date.", "Permanently erase or anonymize expired records while logging certified purge records.", "Support legal hold mechanisms that freeze automated deletion during pending litigation."],
        ["Never retain personal data longer than necessary for the purpose it was collected.", "Test purge scripts in dry-run mode before executing permanent database deletes."])

    # 6. EdTech & Education (10)
    add("spaced-repetition-srs", "SuperMemo SM-2 Spaced Repetition Engine", "EdTech & Education", "Learning Science", "repeat",
        "Implements the SuperMemo SM-2 spaced repetition algorithm, calculating optimal review intervals based on recall ease.",
        ["Record user recall response score on a scale from 0 (complete blackout) to 5 (perfect recall).", "Update item Easiness Factor (EF): EF' = EF + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)).", "Calculate next review interval in days: I(1) = 1, I(2) = 6, I(n) = I(n-1) * EF.", "Schedule flashcard queues prioritizing overdue cards for optimal memory retention."],
        ["Reset review interval back to 1 day if user scores 0-2 (failed recall).", "Cap minimum Easiness Factor at 1.3 to prevent cards becoming stuck in permanent failure loops."])
    add("interactive-quiz-engine", "Dynamic Interactive Coding & Quiz Engine", "EdTech & Education", "Assessment", "help-circle",
        "Generates interactive multiple-choice, fill-in-the-blank, and live code-evaluation quizzes with instant explanations.",
        ["Generate balanced assessment questions covering conceptual theory and practical code debugging.", "Randomize question and answer choices to prevent cheating.", "Provide immediate constructive explanations for both correct and incorrect selections.", "Compute student score percentiles and generate individualized topic strength/weakness diagnostics."],
        ["Craft plausible, educational distractor options that address common beginner misconceptions.", "Include interactive code execution snippets directly inside questions."])
    add("scorm-lms-packager", "SCORM 1.2 / 2004 LMS E-Learning Packager", "EdTech & Education", "E-Learning Standards", "package",
        "Packages interactive HTML5 courseware into standardized SCORM 1.2 and SCORM 2004 manifest zip packages.",
        ["Generate imsmanifest.xml file defining course metadata, organizations, and resource items.", "Implement JavaScript SCORM API wrapper connecting to LMS (API.LMSInitialize, API.LMSSetValue).", "Report lesson status (cmi.core.lesson_status: 'passed', 'failed', 'incomplete').", "Record raw assessment scores and student session time (cmi.core.session_time)."],
        ["Always call LMSCommit() to ensure progress data persists before closing lesson window.", "Test packages in SCORM Cloud to verify cross-LMS compatibility."])
    add("code-sandbox-evaluator", "Automated Code Grading Sandbox", "EdTech & Education", "Automated Grading", "play",
        "Executes and grades student programming submissions against hidden unit test cases inside secure isolated sandboxes.",
        ["Execute student code in isolated container sandbox with restricted syscalls and no network access.", "Run test suites checking edge cases, boundary conditions, and algorithmic complexity.", "Capture stdout, stderr, and execution time; terminate execution if time exceeds 2.0s timeout.", "Calculate student grade percentage and provide targeted debugging hints without revealing solution code."],
        ["Prevent malicious code from escaping sandbox or exhausting host CPU/memory resources.", "Distinguish between compile-time errors, runtime exceptions, and logical assertion failures."])
    add("curriculum-learning-path", "Pedagogical Curriculum & Syllabus Generator", "EdTech & Education", "Instructional Design", "book-open",
        "Structures comprehensive 12-week computer science and software engineering syllabi with prerequisites and milestones.",
        ["Define clear learning objectives following Bloom's Taxonomy (Knowledge, Comprehension, Application, Synthesis).", "Map progressive learning milestones from foundational primitives to advanced capstone projects.", "Curate required reading materials, hands-on lab exercises, and self-assessment quizzes for each module.", "Incorporate milestone portfolio projects that students can showcase to employers."],
        ["Scaffold learning curve smoothly to avoid cognitive overload in early modules.", "Include weekly office hours and peer code review sessions."])
    add("rubric-grading-assistant", "Standardized Grading Rubric Evaluator", "EdTech & Education", "Assessment", "check-square",
        "Constructs multi-criteria evaluation rubrics (Code Quality, Architecture, Testing, Documentation) with detailed feedback.",
        ["Establish explicit rubric criteria with 4 performance levels (Exemplary, Proficient, Developing, Unacceptable).", "Evaluate submitted code repositories against each criteria category.", "Provide specific, constructive inline feedback referencing exact line numbers and code examples.", "Calculate weighted composite score and suggest targeted areas for student improvement."],
        ["Deliver balanced feedback: celebrate what was done well before highlighting areas for improvement.", "Ensure rubric criteria are objective, transparent, and shared with students in advance."])
    add("plagiarism-text-similarity", "Code Similarity & Plagiarism Detector", "EdTech & Education", "Academic Integrity", "eye",
        "Detects code plagiarism and unauthorized collaboration among student submissions using AST tokenization and Winnowing.",
        ["Strip variable names, comments, and whitespace; tokenize code into abstract syntax structures.", "Generate overlapping k-gram hashes from tokenized code streams.", "Apply the Winnowing algorithm to select minimal representative document fingerprints.", "Compute Jaccard similarity index across all pairs of student submissions in the assignment."],
        ["Flag structural clones even when students rename variables or reorder independent functions.", "Provide side-by-side diff highlighting matched code sections for faculty inspection."])
    add("gamification-xp-streaks", "Gamified Learning Streaks & XP System", "EdTech & Education", "Engagement", "award",
        "Implements Duolingo-style daily learning streaks, experience points (XP), leaderboards, and achievement badges.",
        ["Track daily active learning sessions; increment streak counter if completed before midnight in user's timezone.", "Award Experience Points (XP) based on lesson difficulty and accuracy.", "Maintain dynamic weekly league leaderboards (Bronze to Diamond) with Sunday promotion/demotion.", "Award unlockable achievement badges for milestone feats (e.g. '7-Day Streak', 'Code Master')."],
        ["Provide streak freeze power-ups to prevent demoralizing streak loss during unexpected emergencies.", "Emphasize personal mastery rather than purely toxic cutthroat competition."])
    add("flashcard-anki-exporter", "Anki (.apkg) Flashcard Deck Exporter", "EdTech & Education", "Study Tools", "download",
        "Compiles structured study notes into native Anki flashcard deck packages (.apkg) with media and cloze deletions.",
        ["Format flashcard notes into question-and-answer pairs or fill-in-the-blank cloze deletions ({{c1::answer}}).", "Embed code syntax highlighting with custom CSS styling.", "Package card data, media assets, and SQLite database schema into zipped .apkg archive.", "Enable multi-tag categorization (e.g. #algorithms, #python, #system-design) for filtered study."],
        ["Keep flashcard content atomized: test one distinct concept per card.", "Use cloze deletions for vocabulary and code keyword memorization."])
    add("student-mastery-analytics", "Bayesian Knowledge Tracing (BKT) Engine", "EdTech & Education", "Analytics", "trending-up",
        "Models student mastery of individual skills using Bayesian Knowledge Tracing (BKT), forecasting review readiness.",
        ["Initialize student prior knowledge probability P(L0) for each skill tag.", "Update mastery probability based on student answer correctness, slip rate, and guess rate.", "Flag student as having mastered skill when P(Ln) exceeds 95% threshold.", "Recommend personalized remedial exercises targeting skills with dropping mastery probabilities."],
        ["Differentiate between lucky guesses and careless slips on known concepts.", "Visualize individual and class-wide skill mastery heatmaps for instructors."])

    # 7. Real Estate & PropTech (10)
    add("dcf-property-valuation", "Real Estate DCF & Net Present Value (NPV)", "Real Estate & PropTech", "Valuation", "dollar-sign",
        "Builds institutional 10-year Discounted Cash Flow (DCF) real estate models calculating Net Present Value and IRR.",
        ["Forecast Gross Potential Rent, vacancy rates, effective gross income, and operating expenses (OpEx).", "Derive Net Operating Income (NOI) for each year across the 10-year holding period.", "Calculate terminal property exit value using capitalization rate (Cap Rate).", "Discount projected cash flows and terminal value to derive Net Present Value (NPV) and Internal Rate of Return (IRR)."],
        ["Stress test terminal Cap Rate expansion scenarios (+50 to +150 bps).", "Include capital expenditure (CapEx) reserves for roof, HVAC, and structural maintenance."])
    add("mortgage-amortization-calc", "Mortgage Amortization & PMI Calculator", "Real Estate & PropTech", "Mortgage Finance", "calculator",
        "Calculates monthly mortgage payments, Private Mortgage Insurance (PMI), property tax escrows, and amortization.",
        ["Calculate monthly principal and interest payments given loan amount, interest rate, and term (15 or 30 years).", "Compute Private Mortgage Insurance (PMI) until loan-to-value (LTV) drops below 80%.", "Incorporate annual property taxes, homeowner insurance, and HOA fees into total PITI payment.", "Generate annual payoff progress graphs showing interest-to-principal transition over time."],
        ["Provide side-by-side comparison between 15-year and 30-year loan scenarios.", "Display total interest paid over the entire life of the loan to highlight cost of borrowing."])
    add("mls-rets-data-parser", "MLS RETS & RESO Web API Listing Parser", "Real Estate & PropTech", "Property Data", "database",
        "Parses MLS real estate property listings via RESO Web API and legacy RETS feeds, normalizing attributes.",
        ["Authenticate with MLS servers using OAuth2 or Digest authentication.", "Query property listings with OData filter expressions (status eq 'Active' and price le 750000).", "Normalize property fields (bedrooms, bathrooms, square footage, lot size, architectural style).", "Download and optimize high-resolution property listing photo carousels."],
        ["Comply with MLS display guidelines: show listing broker attribution and MLS disclaimer text.", "Sync updates incrementally using modification timestamp filters."])
    add("lease-agreement-analyzer", "Commercial & Residential Lease Analyzer", "Real Estate & PropTech", "Legal", "file-text",
        "Analyzes commercial leases, auditing Common Area Maintenance (CAM) charges, base years, and escalation clauses.",
        ["Identify lease structure: Triple Net (NNN), Modified Gross, or Full-Service Gross lease.", "Audit base rent escalation clauses (fixed percentage, CPI inflation adjustments).", "Calculate tenant proportionate share of Common Area Maintenance (CAM) and building operating expenses.", "Flag critical option dates: renewal option notice windows and expansion rights."],
        ["Verify tenant audit rights regarding landlord annual CAM reconciliation statements.", "Highlight personal guarantee obligations and security deposit return conditions."])
    add("cash-on-cash-roi", "Rental Property Cash-on-Cash Return Calculator", "Real Estate & PropTech", "Investment Analysis", "percent",
        "Calculates Cash-on-Cash Return, Cap Rate, Gross Rent Multiplier (GRM), and monthly cash flow for rental properties.",
        ["Determine Total Initial Cash Invested: down payment + closing costs + initial rehab expenses.", "Calculate Net Annual Pre-Tax Cash Flow: Gross Rent - Vacancy - Expenses - Debt Service.", "Compute Cash-on-Cash Return: (Net Annual Cash Flow / Total Cash Invested) * 100.", "Calculate Cap Rate: (Net Operating Income / Purchase Price) * 100."],
        ["Never omit vacancy allowances (budget at least 5-8% annual vacancy).", "Target minimum 8-12% Cash-on-Cash return for residential investment properties."])
    add("floorplan-svg-visualizer", "2D Architectural Floorplan SVG Visualizer", "Real Estate & PropTech", "Architecture", "layout",
        "Renders interactive 2D architectural room floorplans with accurate scale measurements and furniture layouts.",
        ["Parse architectural room coordinate boundaries, wall thicknesses, door swings, and window openings.", "Render vector SVG floorplans with zoomable pan controls and measurement callouts.", "Calculate exact square footage per room and total gross internal area (GIA).", "Enable interactive room hover states revealing dimensions and sunlight orientation."],
        ["Maintain true architectural aspect ratios to prevent spatial distortion.", "Label room functions clearly (Master Bedroom, Kitchen, Living Room)."])
    add("property-tax-estimator", "Municipal Property Tax & Assessment Estimator", "Real Estate & PropTech", "Tax Analysis", "home",
        "Estimates annual municipal property taxes based on local county assessed valuations, millage rates, and exemptions.",
        ["Lookup local county assessment ratio and total municipal millage rates.", "Compute assessed property value from recent fair market purchase price.", "Apply statutory tax exemptions (Homestead exemption, Senior citizen exemption, Veteran exemption).", "Calculate annual and monthly escrow property tax liabilities."],
        ["Warn buyers of potential post-sale tax reassessment jumps when purchase price exceeds historical assessed value.", "Account for special assessment district fees (Mello-Roos, municipal utility bonds)."])
    add("comparable-cma-analyzer", "Comparative Market Analysis (CMA) Engine", "Real Estate & PropTech", "Valuation", "search",
        "Generates automated Comparative Market Analysis (CMA) reports finding recent comparable sales (comps).",
        ["Search recent nearby closed sales within 0.5 to 1.0 mile radius matching property type.", "Filter comps sold within the last 3-6 months with similar square footage (±15%).", "Apply dollar adjustments for differences in bedrooms, bathrooms, pool, garage, and condition.", "Calculate weighted average indicated market value and recommended listing price range."],
        ["Give greatest weight to the most recent comps on the same subdivision or street.", "Exclude distressed foreclosure and short sales from standard market comps."])
    add("airbnb-str-yield-calc", "Short-Term Rental (Airbnb) Yield & Occupancy", "Real Estate & PropTech", "Hospitality", "calendar",
        "Forecasts short-term vacation rental gross revenue, Average Daily Rate (ADR), and seasonal occupancy rates.",
        ["Ingest local short-term rental market data (AirDNA / Mashvisor averages).", "Model seasonal monthly occupancy curves and dynamic weekend/weekday Average Daily Rates (ADR).", "Deduct operating expenses: cleaning fees, platform commissions (3%), transient occupancy taxes, utilities.", "Compare projected STR net returns against traditional long-term residential lease yield."],
        ["Check municipal zoning bylaws and HOA restrictions regarding short-term rentals before purchasing.", "Budget for professional photography and interior furnishing capital costs."])
    add("escrow-closing-statement", "Real Estate Closing Settlement Statement", "Real Estate & PropTech", "Closing Settlement", "check-circle",
        "Generates standardized buyer and seller closing settlement accounting statements (ALTA / HUD-1 format).",
        ["Reconcile purchase price, earnest money deposit, and new lender mortgage loan amounts.", "Prorate annual property taxes, HOA fees, and prepaid utility bills to exact closing date.", "Itemize closing settlement fees: title search, title insurance, recording fees, escrow fees, transfer taxes.", "Calculate net cash required from buyer to close and net sales proceeds due to seller."],
        ["Debits and credits on settlement statements must reconcile with zero discrepancies.", "Verify funds are wired via secure verified bank instructions to prevent wire fraud."])

    # 8. Cybersecurity & Threat Intelligence (10)
    add("threat-model-stride", "STRIDE Threat Modeling Architecture", "Cybersecurity", "Threat Modeling", "shield-alert",
        "Conducts comprehensive threat modeling across system data-flow diagrams using the Microsoft STRIDE framework.",
        ["Deconstruct system into Processes, Data Stores, Data Flows, and External Entities.", "Evaluate each element against STRIDE categories: Spoofing, Tampering, Repudiation, Information Disclosure, Denial of Service, Elevation of Privilege.", "Score identified threats using DREAD or CVSS v3.1 methodology.", "Formulate actionable engineering mitigations and security boundary controls."],
        ["Threat model early in the architectural design phase before writing code.", "Re-evaluate threat models whenever major data flows or external integrations change."])
    add("cve-vulnerability-scanner", "Software Bill of Materials (SBOM) & CVE Scanner", "Cybersecurity", "Vulnerability Management", "search",
        "Scans application dependencies, container images, and packages against the National Vulnerability Database (NVD).",
        ["Generate detailed Software Bill of Materials (SBOM) in CycloneDX or SPDX JSON format.", "Query OSV (Open Source Vulnerabilities) and NVD databases matching package versions against known CVEs.", "Filter false positives by evaluating vulnerability reachability in actual execution call-graphs.", "Generate remediation upgrade roadmaps prioritizing Critical and High severity findings."],
        ["Track Common Weakness Enumeration (CWE) patterns to eliminate root causes across the team.", "Establish automated CI/CD build breaks for unmitigated Critical CVEs."])
    add("zero-trust-network-policy", "Zero-Trust Kubernetes Network Policies", "Cybersecurity", "Network Security", "lock",
        "Designs default-deny Kubernetes NetworkPolicy manifests and service mesh mTLS communication boundaries.",
        ["Apply cluster-wide default-deny ingress and egress NetworkPolicy manifests.", "Define explicit ingress rules allowing traffic only from designated microservice pod labels and ports.", "Configure Istio or Linkerd service mesh with STRICT mutual TLS (mTLS) between all pods.", "Restrict egress traffic strictly to whitelisted external API domain endpoints."],
        ["Never trust internal pod-to-pod network traffic by default.", "Log network policy connection drops to detect internal lateral movement attempts."])
    add("incident-response-runbook", "SANS/NIST Incident Response Playbook", "Cybersecurity", "Incident Response", "alert-triangle",
        "Executes standardized 6-phase incident response playbooks (Preparation, Detection, Containment, Eradication, Recovery, Lessons Learned).",
        ["Phase 1: Detection - Triage alerts, analyze indicators of compromise (IOCs), and scope the breach boundary.", "Phase 2: Containment - Isolate infected host machines from the network, revoke compromised API keys and session tokens.", "Phase 3: Eradication - Remove persistence backdoors, malware binaries, and compromised credentials.", "Phase 4: Recovery - Restore clean systems from verified immutable backups and monitor closely."],
        ["Preserve forensic evidence (memory dumps, disk images, network PCAPs) before rebooting machines.", "Conduct a blameless post-mortem retrospective within 48 hours to patch operational gaps."])
    add("phishing-header-analyzer", "Email Header Forensics & SPF/DKIM/DMARC", "Cybersecurity", "Email Security", "mail",
        "Analyzes raw RFC 822 email headers, verifying SPF alignment, DKIM cryptographic signatures, and DMARC enforcement.",
        ["Extract 'Received:' routing hops to trace the true originating mail server IP address.", "Validate Sender Policy Framework (SPF) record matching sending IP against authorized domain list.", "Verify DomainKeys Identified Mail (DKIM) cryptographic signature validity.", "Evaluate Domain-based Message Authentication (DMARC) alignment and policy enforcement (reject/quarantine)."],
        ["Look for lookalike domains (punycode homograph attacks, subtle character replacements).", "Check sender IP against global spam and botnet blocklists (Spamhaus, SURBL)."])
    add("docker-cis-bench-audit", "CIS Docker & Container Hardening Audit", "Cybersecurity", "Container Security", "box",
        "Audits container runtimes and Dockerfiles against Center for Internet Security (CIS) Docker Benchmark guidelines.",
        ["Ensure container processes run under an unprivileged dedicated non-root UID/GID.", "Verify root filesystem is mounted read-only (--read-only) with temporary write paths on tmpfs.", "Drop dangerous Linux kernel capabilities (cap-drop=ALL, cap-add=NET_BIND_SERVICE).", "Disable inter-container communication on the default Docker bridge."],
        ["Set CPU and memory resource limits on all containers to prevent host DoS.", "Never expose the Docker daemon Unix socket (/var/run/docker.sock) inside untrusted containers."])
    add("secret-leak-scanner", "Entropy & Regex Secret Leak Scanner", "Cybersecurity", "Secret Scanning", "key",
        "Scans source code repositories and git commit history for leaked API keys, private certificates, and passwords.",
        ["Scan files using high-entropy Shannon calculation algorithms to detect randomized secret strings.", "Apply specialized regex patterns matching AWS, Stripe, GitHub, OpenAI, and Google API key formats.", "Scan entire git commit history including deleted files and historical branches.", "Automate pre-commit hooks preventing developers from committing secrets to remote repositories."],
        ["Rotate any discovered leaked secret immediately; never assume it was undiscovered.", "Store credentials exclusively in environment variables or hardware key vaults."])
    add("honeypot-telemetry-parser", "Honeypot Telemetry & Threat Intelligence", "Cybersecurity", "Threat Intel", "eye",
        "Deploys low-interaction honeypots (Cowrie, Dionaea), capturing attacker brute-force attempts and payload binaries.",
        ["Simulate vulnerable SSH/Telnet terminal sessions capturing attacker keystrokes and shell commands.", "Extract submitted username/password combinations to build threat credential dictionaries.", "Capture and quarantine downloaded malware payload binaries for sandbox analysis.", "Extract attacker IP addresses and contribute threat intelligence feeds to community firewalls."],
        ["Isolate honeypots on quarantined network segments with zero access to internal production networks.", "Analyze emerging automated attack trends and zero-day scanner behavior."])
    add("ssl-tls-hardening-audit", "SSL/TLS Cipher Suite & Handshake Hardening", "Cybersecurity", "Cryptography", "shield-check",
        "Audits web server SSL/TLS configurations, disabling insecure legacy protocols (TLS 1.0, 1.1) and weak ciphers.",
        ["Enforce TLS 1.2 and TLS 1.3 exclusively; disable SSLv3, TLS 1.0, and TLS 1.1.", "Configure modern forward-secrecy cipher suites (ECDHE-ECDSA-AES256-GCM-SHA384, ChaCha20-Poly1305).", "Enable HTTP Strict Transport Security (HSTS) with long max-age and preload directive.", "Implement Online Certificate Status Protocol (OCSP) stapling for fast, privacy-preserving revocation checks."],
        ["Achieve A+ rating on Qualys SSL Labs server test.", "Renew TLS certificates automatically 30 days prior to expiration via ACME / Let's Encrypt."])
    add("ddos-mitigation-rules", "DDoS Mitigation & Rate-Limiting Rules", "Cybersecurity", "DDoS Defense", "sliders",
        "Constructs multi-layered DDoS defense rules: Cloudflare WAF expressions, SYN flood protection, and IP reputation filters.",
        ["Configure SYN cookies and tune Linux kernel TCP stack (tcp_max_syn_backlog, tcp_syncookies).", "Implement edge WAF challenge rules for traffic surges exceeding normal request thresholds.", "Block known malicious ASN networks, anonymous open proxies, and TOR exit nodes from sensitive endpoints.", "Deploy IP reputation rate limiting with progressive CAPTCHA challenges during attacks."],
        ["Protect origin IP address; route all public traffic exclusively through reverse proxy CDN.", "Maintain an emergency static under-attack landing page mode."])

    # 9. Gaming & Simulation (10)
    add("astar-pathfinding-grid", "Optimized A* Grid & Navmesh Pathfinding", "Gaming & Simulation", "Pathfinding", "navigation",
        "Implements high-performance A* pathfinding algorithms with Manhattan/Euclidean heuristics and diagonal smoothing.",
        ["Represent game world as 2D/3D navigation grid or navigation mesh (navmesh) polygons.", "Implement priority queue (binary heap) managing open and closed traversal sets.", "Compute f(n) = g(n) + h(n) heuristic cost from start to target coordinates.", "Apply line-of-sight raycasting to smooth jagged grid path corners into natural movement."],
        ["Cache computed paths for stationary targets to avoid redundant recalculations.", "Use hierarchical pathfinding (HPA*) for expansive open-world game maps."])
    add("quadtree-collision-engine", "Spatial Partitioning Quadtree Collision", "Gaming & Simulation", "Physics", "grid",
        "Constructs spatial partitioning quadtrees for 2D game worlds, reducing collision detection complexity from O(n²) to O(n log n).",
        ["Subdivide 2D game world space recursively into four quadrants when entity capacity threshold is exceeded.", "Insert moving dynamic entities (players, projectiles, enemies) into matching spatial nodes.", "Query only entities sharing common leaf quadrants during broadphase collision detection.", "Execute precise narrowphase geometric bounding-box (AABB) checks on candidate pairs."],
        ["Clear and rebuild or update quadtree dynamically on each simulation tick.", "Tune node capacity threshold (e.g. 4-8 entities) to balance tree depth vs iteration overhead."])
    add("npc-behavior-tree", "Hierarchical Behavior Trees & Game AI", "Gaming & Simulation", "Artificial Intelligence", "git-branch",
        "Engineers reactive game AI using hierarchical Behavior Trees: Composite nodes (Selector, Sequence), Decorators, and Tasks.",
        ["Build tree root evaluating Blackboard game state memory (health, enemy visible, ammo).", "Implement Selector nodes (fallback priority) and Sequence nodes (ordered execution).", "Add Decorator nodes for condition checks, cooldown timers, and loop limits.", "Execute leaf action tasks: Patrol, InvestigateSound, SeekCover, AttackTarget."],
        ["Keep behavior tree actions modular and reusable across enemy archetypes.", "Add perception sensor cones for vision and hearing radius events."])
    add("procedural-dungeon-gen", "Procedural Dungeon Generation (BSP)", "Gaming & Simulation", "Procedural Generation", "map",
        "Generates endless procedural roguelike dungeon layouts using Binary Space Partitioning (BSP) and cellular automata.",
        ["Partition rectangular map canvas recursively into binary sub-regions using randomized split axes.", "Place randomized rooms inside leaf partition boundaries leaving corridor margins.", "Connect sister rooms with horizontal and vertical passageways.", "Apply cellular automata smoothing steps to carve natural cave walls and organic caverns."],
        ["Verify map connectivity using flood-fill algorithm; guarantee player can reach exit.", "Seed generation with random seeds to enable repeatable dungeon runs."])
    add("sprite-atlas-packer", "MaxRects 2D Sprite Sheet Texture Atlas", "Gaming & Simulation", "Graphics", "package",
        "Packs heterogeneous 2D sprite frames into a compact square texture atlas using the MaxRects bin packing algorithm.",
        ["Sort individual sprite images by height or area in descending order.", "Find best candidate free rectangle in atlas matching sprite dimensions (Best-Short-Side-Fit).", "Split remaining free space into new maximal sub-rectangles.", "Generate JSON spritesheet metadata mapping frame names, UV coordinates, and trim margins."],
        ["Add 1-2 pixel padding around sprites to prevent texture bleeding during bilinear interpolation.", "Keep atlas dimensions to power-of-two (1024x1024, 2048x2048) for GPU texture compatibility."])
    add("game-economy-simulator", "Game Economy Faucet & Sink Simulator", "Gaming & Simulation", "Game Economy", "dollar-sign",
        "Models virtual game currency flows, analyzing faucets, sinks, inflation curves, and player progression pacing.",
        ["Define currency faucets: quest completion rewards, daily logins, monster loot drops.", "Define currency sinks: gear crafting, repair costs, auction house taxes, cosmetic upgrades.", "Simulate 10,000 synthetic player lifecycles across 90 days measuring currency accumulation.", "Balance faucet-to-sink ratios to eliminate hyperinflation in multiplayer game economies."],
        ["Provide meaningful luxury sinks for end-game ultra-wealthy players.", "Monitor black-market real-money trading (RMT) incentives created by scarcity imbalances."])
    add("physics-verlet-rope", "Verlet Integration Particle & Rope Physics", "Gaming & Simulation", "Physics", "activity",
        "Simulates realistic 2D cloth, rope, and particle ragdoll physics using Verlet integration and distance constraints.",
        ["Compute particle positions based on current position and previous position: x' = 2x - x_prev + a * dt².", "Enforce distance constraints between connected rope joints over multiple relaxation iterations.", "Handle environmental gravity, air resistance damping, and ground collision planes.", "Render smooth ropes and swaying foliage reacting realistically to player movement."],
        ["Verlet integration is unconditionally stable and computationally lighter than Euler physics.", "Increase constraint relaxation iterations to make ropes stiffer and less stretchy."])
    add("audio-soundscape-mixer", "Web Audio Positional 3D Soundscape", "Gaming & Simulation", "Audio", "volume-2",
        "Engineers immersive 3D spatial soundscapes using Web Audio API PannerNode and dynamic background crossfaders.",
        ["Initialize Web Audio AudioListener representing the player's in-game ears.", "Attach PannerNode to audio sources, positioning them in 3D world space (x, y, z).", "Apply distance attenuation rolloff (inverse or exponential distance models).", "Crossfade dynamically between ambient environmental tracks based on player biome location."],
        ["Preload short sound effects (.wav, .ogg) into in-memory audio buffers for zero-latency playback.", "Clamp maximum volume to prevent acoustic clipping distortion."])
    add("savegame-checksum-cipher", "Tamper-Resistant Game Save Serializer", "Gaming & Simulation", "Game Security", "save",
        "Serializes and encrypts player save-state files with AES-GCM and HMAC-SHA256 checksums to prevent hex-editing cheats.",
        ["Serialize game world state, player inventory, and progression into compact binary or JSON payload.", "Calculate HMAC-SHA256 signature using a hidden internal secret key salt.", "Encrypt save-state payload using AES-256-GCM authenticated encryption.", "Verify cryptographic signature upon load; reject modified or tampered save files."],
        ["Never store critical multiplayer game state on client devices; maintain server authority.", "Maintain backup rotational save slots (.bak1, .bak2) to prevent save file corruption."])
    add("leaderboard-elo-ranking", "Multiplayer ELO & Glicko-2 Matchmaking", "Gaming & Simulation", "Matchmaking", "award",
        "Implements competitive matchmaking and skill rating calculations using ELO and Glicko-2 rating systems.",
        ["Calculate expected win probability: E_A = 1 / (1 + 10^((R_B - R_A) / 400)).", "Update player ratings post-match: R'_A = R_A + K * (S_A - E_A).", "Incorporate rating deviation and volatility (Glicko-2) to measure skill confidence.", "Group queued players into balanced matchmaking lobbies based on comparable skill ratings."],
        ["Scale K-factor: higher for new unranked players, lower for seasoned grandmasters.", "Expand matchmaking rating search radius gradually over queue wait time."])

    # 10. IoT, Hardware & Cyber-Physical (10)
    add("mqtt-telemetry-broker", "MQTT IoT Telemetry Broker Client", "IoT & Cyber-Physical", "Networking", "radio",
        "Builds resilient MQTT client pipelines handling sensor telemetry streaming, QoS levels, and retained messages.",
        ["Connect to MQTT broker (Mosquitto, EMQX) over secure MQTTS (TLS 8883).", "Configure Quality of Service levels: QoS 0 (at most once), QoS 1 (at least once), QoS 2 (exactly once).", "Publish compact JSON or Protocol Buffer sensor telemetry to topic hierarchies (devices/{id}/telemetry).", "Set Last Will and Testament (LWT) message to detect abnormal device offline drops automatically."],
        ["Keep MQTT keep-alive ping intervals tuned to conserve battery.", "Use clean session=false and persistent client IDs for reliable reconnects without lost messages."])
    add("modbus-tcp-sensor-reader", "Modbus TCP Industrial Automation Reader", "IoT & Cyber-Physical", "Industrial Protocols", "cpu",
        "Reads and decodes industrial PLC registers over Modbus TCP, parsing coils, discrete inputs, and holding registers.",
        ["Establish TCP connection to industrial PLC or RTU gateway on port 502.", "Send Modbus function code requests (FC01 Read Coils, FC03 Read Holding Registers).", "Unpack binary register byte arrays into IEEE 754 floating-point numbers or 32-bit integers.", "Handle byte-swapping (Big-Endian vs Little-Endian) matching equipment specifications."],
        ["Handle Modbus exception response codes (01 Illegal Function, 02 Illegal Data Address).", "Poll registers in batch ranges rather than single register reads to minimize network overhead."])
    add("firmware-ota-packager", "Microcontroller Firmware OTA Update Packager", "IoT & Cyber-Physical", "Embedded Systems", "package",
        "Packages, signs, and validates Over-The-Air (OTA) firmware binaries for ESP32 and ARM Cortex microcontrollers.",
        ["Compile firmware binary (.bin) and extract exact image byte size.", "Compute CRC32 checksum and SHA-256 cryptographic digest of the firmware image.", "Sign firmware header with private ECDSA key for hardware bootloader verification.", "Serve chunked OTA updates with rollback protection if the new firmware fails initial boot self-test."],
        ["Maintain dual-partition A/B flash layout to allow rollback if update is interrupted.", "Verify battery voltage before permitting OTA flashing to begin."])
    add("esp32-serial-telemetry", "High-Speed Serial COM Port Data Parser", "IoT & Cyber-Physical", "Serial Communication", "terminal",
        "Streams and parses high-baudrate (115200 / 921600 bps) serial data streams from Arduino/ESP32 microcontrollers.",
        ["Open hardware serial port with configurable baud rate, 8 data bits, no parity, 1 stop bit (8-N-1).", "Implement circular ring buffer to prevent incoming serial buffer overflow during processing bursts.", "Parse delimited serial frames (newline, comma-separated values, or binary COBS framing).", "Validate frame checksums before decoding telemetry into application objects."],
        ["Run serial reading loop in a dedicated background worker thread.", "Handle USB cable disconnect and reconnect events cleanly without crashing."])
    add("low-power-sleep-optimizer", "Battery Life & Deep-Sleep Duty Cycle", "IoT & Cyber-Physical", "Power Optimization", "battery-charging",
        "Optimizes battery life for remote IoT sensor nodes, modeling deep sleep cycles and power consumption profiles.",
        ["Measure active current draw (radio transmission, sensor reading) vs deep-sleep quiescent current (microamps).", "Calculate duty cycle: percentage of time spent active vs sleeping.", "Configure hardware RTC timer and external GPIO wake-up interrupt triggers.", "Power down internal peripherals (ADC, Wi-Fi modem, Bluetooth, flash memory) during deep sleep."],
        ["Target sub-15 microamp deep sleep current for multi-year battery operation.", "Batch multiple sensor readings in memory before waking radio to transmit."])
    add("can-bus-frame-parser", "Automotive CAN Bus 2.0B Frame & DBC Parser", "IoT & Cyber-Physical", "Automotive", "truck",
        "Decodes raw automotive Controller Area Network (CAN) bus frames using standard DBC database definitions.",
        ["Listen to raw 11-bit standard and 29-bit extended CAN arbitration IDs over SocketCAN or CAN-USB.", "Parse DBC file defining signal bit positions, lengths, scaling factors, and offsets.", "Extract physical vehicle signals: Engine RPM, Vehicle Speed, Throttle Position, Coolant Temperature.", "Filter broadcast frames by arbitration ID mask to focus on target ECUs."],
        ["Never inject unauthorized control messages onto safety-critical automotive CAN buses.", "Handle signed and unsigned integers and endianness specified in the DBC signal definition."])
    add("edge-ai-tinyml-inference", "TinyML Microcontroller Inference (TFLite Micro)", "IoT & Cyber-Physical", "Embedded AI", "zap",
        "Deploys quantized INT8 neural network models onto ARM Cortex-M microcontrollers using TensorFlow Lite for Microcontrollers.",
        ["Quantize trained neural network to full INT8 precision using post-training quantization.", "Convert model into a C byte array constant (model_data.h).", "Allocate static tensor arena memory on the microcontroller (avoid dynamic heap allocation).", "Execute inference loop on live sensor inputs (accelerometer gesture recognition, audio keyword spotting)."],
        ["Keep tensor arena memory strictly within target microcontroller SRAM limits (typically <64KB).", "Benchmark inference latency per cycle; verify execution finishes within real-time sensor deadlines."])
    add("gpio-pwm-control-helper", "Hardware GPIO & PWM Motor Controller", "IoT & Cyber-Physical", "Hardware Control", "sliders",
        "Controls hardware GPIO pins, pulse-width modulation (PWM) duty cycles, and stepper motor stepping frequencies.",
        ["Initialize target GPIO pins in input, output, or alternate function PWM modes.", "Set PWM frequency (e.g. 20kHz to eliminate audible coil whine) and adjust duty cycle from 0% to 100%.", "Implement smooth acceleration and deceleration ramp profiles for stepper motors.", "Add hardware debouncing or software timer debouncing on mechanical pushbutton inputs."],
        ["Always use external flyback protection diodes and transistor/MOSFET drivers for inductive motor loads.", "Never draw more than maximum rated current from microcontroller GPIO pins."])
    add("sensor-kalman-filter", "Kalman Filter Sensor Noise Reduction", "IoT & Cyber-Physical", "Signal Processing", "activity",
        "Implements 1D and multi-dimensional Kalman filters fusing accelerometer, gyroscope, and GPS sensor measurements.",
        ["Define state transition matrix, measurement matrix, process noise covariance Q, and measurement noise covariance R.", "Execute Prediction step: project state estimate and error covariance forward in time.", "Execute Update step: compute Kalman Gain and update state estimate with new sensor measurement.", "Output smoothed, drift-compensated orientation, velocity, and position vectors."],
        ["Tune process noise Q vs measurement noise R to balance responsiveness against noise filtering.", "Use Extended Kalman Filter (EKF) for non-linear robotics kinematics."])
    add("ble-gatt-profile-builder", "Bluetooth Low Energy (BLE) GATT Profile", "IoT & Cyber-Physical", "Wireless", "bluetooth",
        "Designs custom Bluetooth Low Energy (BLE) GATT servers, defining Services, Characteristics, and Notifications.",
        ["Declare custom 128-bit UUIDs for proprietary BLE service definitions.", "Define GATT characteristics with granular read, write, and notify properties.", "Implement Client Characteristic Configuration Descriptor (CCCD) handling for push notifications.", "Construct advertising packet payloads containing service UUIDs and localized device name."],
        ["Keep advertising payload strictly under the 31-byte legacy BLE packet limit.", "Encrypt sensitive BLE characteristics using Bluetooth Security Mode 1 Level 4 (LE Secure Connections)."])

    return skills
