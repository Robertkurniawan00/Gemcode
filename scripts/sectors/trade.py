"""
Trade & Quantitative Finance Skills (45 Skills)
"""

def get_trade_skills():
    skills = []

    def add(id, name, category, icon, description, steps, best_practices):
        prompt = (
            f"You are operating under the /{id} specialized directive ({name} - Trade & Quantitative Finance / {category}).\n\n"
            f"### Objective:\n{description}\n\n"
            f"### Standard Operating Procedure:\n" +
            "\n".join(f"{i+1}. {s}" for i, s in enumerate(steps)) + "\n\n"
            f"### Best Practices & Quality Standards:\n" +
            "\n".join(f"- {bp}" for bp in best_practices) + "\n\n"
            "Execute this financial and algorithmic workflow with mathematical rigor, strict risk controls, and zero survivorship bias."
        )
        skills.append({
            "id": id,
            "name": name,
            "command": f"/{id}",
            "sector": "Trade & Finance",
            "category": category,
            "icon": icon,
            "description": description,
            "prompt_template": prompt
        })

    # Algorithmic Trading Strategies (10)
    add("bollinger-mean-reversion", "Bollinger Bands Mean-Reversion Bot", "Trading Strategies", "activity",
        "Constructs statistical mean-reversion trading algorithms using Bollinger Bands (20 SMA, 2 standard deviations).",
        ["Calculate 20-period Simple Moving Average and standard deviation of closing prices.", "Derive Upper Band (SMA + 2σ) and Lower Band (SMA - 2σ) and %B indicator.", "Generate buy signal when price crosses above Lower Band from oversold zone.", "Generate sell/exit signal when price reaches SMA baseline or Upper Band."],
        ["Incorporate RSI (<30 for buy, >70 for sell) to filter false breakouts.", "Always enforce a hard stop-loss outside the extreme standard deviation band."])
    add("ema-ribbon-trend", "EMA Ribbon Trend-Following Strategy", "Trading Strategies", "trending-up",
        "Builds multi-timeframe trend-following algorithms using an Exponential Moving Average (EMA 8, 21, 55, 200) ribbon.",
        ["Compute EMA series across multiple periods (8, 21, 55, 200).", "Detect bullish ribbon expansion when shorter EMAs are stacked above longer EMAs.", "Enter long positions on pullbacks towards the 21 or 55 EMA during strong uptrends.", "Exit or trail stops when shorter EMAs cross below intermediate EMAs."],
        ["Never trade counter to the 200 EMA macro trend direction.", "Wait for bar close confirmation to avoid false intraday wick crossovers."])
    add("rsi-divergence-breakout", "RSI Regular & Hidden Divergence Bot", "Trading Strategies", "maximize-2",
        "Detects bullish and bearish RSI divergences against price swings to anticipate high-probability market reversals.",
        ["Identify local swing highs and swing lows in price chart series.", "Calculate corresponding 14-period Relative Strength Index (RSI) peak and trough values.", "Flag Bullish Divergence when price makes Lower Low but RSI makes Higher Low.", "Execute trade with stop-loss placed right below the swing low trigger bar."],
        ["Filter divergences occurring outside overbought (>70) or oversold (<30) territories.", "Wait for a market structure break (MSB) candlestick for entry confirmation."])
    add("macd-histogram-momentum", "MACD Zero-Lag Histogram Momentum", "Trading Strategies", "bar-chart-2",
        "Engineers momentum breakout strategies using MACD (12, 26, 9) signal crossovers and histogram acceleration.",
        ["Calculate Fast EMA (12), Slow EMA (26), and MACD Line (Fast - Slow).", "Compute 9-period Signal line and MACD Histogram (MACD Line - Signal).", "Detect histogram momentum shift when bars turn green/positive while below zero line.", "Enter momentum breakout when MACD line crosses zero into positive territory."],
        ["Beware of choppy sideways markets; pair with Average Directional Index (ADX > 25).", "Use trailing stops based on Parabolic SAR or ATR multiples."])
    add("vwap-institutional-intraday", "VWAP Intraday Institutional Execution", "Trading Strategies", "clock",
        "Implements institutional Volume-Weighted Average Price (VWAP) execution algorithms with standard deviation bands.",
        ["Compute cumulative price-volume product divided by cumulative volume from market open.", "Calculate 1st, 2nd, and 3rd standard deviation bands around the intraday VWAP line.", "Execute passive institutional limit orders near VWAP line to minimize market impact.", "Fade extreme extensions at the 3rd standard deviation band during range-bound sessions."],
        ["Reset VWAP accumulator strictly at the beginning of each trading session.", "Monitor volume spikes at VWAP touches to detect institutional participation."])
    add("grid-trading-marketmaker", "Automated Grid Trading Bot", "Trading Strategies", "grid",
        "Constructs automated arithmetic and geometric grid trading bots that profit from sideways volatility and chop.",
        ["Establish upper and lower price boundaries based on historical volatility and ATR.", "Divide price interval into N equidistant grid levels with alternating limit buy/sell orders.", "Execute automatic profit-taking when a buy level triggers and rebounds to the next grid tier.", "Maintain real-time inventory rebalancing to avoid directional skew accumulation."],
        ["Include emergency stop-out triggers if price violently breaks outside the grid band.", "Factor exchange maker/taker fee schedules into minimum grid spacing calculations."])
    add("pairs-trading-statistical-arb", "Statistical Arbitrage & Pairs Trading", "Trading Strategies", "git-commit",
        "Identifies cointegrated asset pairs and executes market-neutral statistical arbitrage based on spread Z-scores.",
        ["Perform Augmented Dickey-Fuller (ADF) and Engle-Granger tests to verify cointegration.", "Calculate dynamic hedge ratio between asset pair using rolling Ordinary Least Squares (OLS).", "Compute spread time-series and normalize into Z-score (Spread - Mean) / StdDev.", "Enter long underperforming asset and short outperforming asset when Z-score > 2.0; exit at Z=0."],
        ["Hedge currency and beta exposure to maintain strict market neutrality.", "Close positions immediately if cointegration breaks down or correlation collapses."])
    add("order-flow-cumulative-delta", "Cumulative Volume Delta (CVD) Strategy", "Trading Strategies", "shuffle",
        "Analyzes aggressive buyer vs seller order flow using Cumulative Volume Delta (CVD) and footprint charts.",
        ["Differentiate aggressive market buy orders from market sell orders using bid/ask tick rule.", "Aggregate delta (Buy Volume - Sell Volume) into Cumulative Volume Delta (CVD) series.", "Detect absorption when price makes new high but CVD fails to make new high (divergence).", "Enter reversal trades when aggressive volume is absorbed by passive limit orders."],
        ["Use tick-level trade tape data rather than aggregated minute bars for fidelity.", "Identify high-volume nodes (POC - Point of Control) as key support/resistance pivots."])
    add("breakout-donchian-channel", "Turtle Trading Donchian Breakout", "Trading Strategies", "shield",
        "Implements classic Turtle Trading trend breakout rules using 20-day and 55-day Donchian Channels with ATR pyramiding.",
        ["Compute 20-day and 55-day highest high and lowest low price channels.", "Enter long when price surpasses the 20-day high; enter short when price breaks 20-day low.", "Calculate position unit sizing using 20-day Average True Range (N = ATR / price).", "Pyramid additional units every 0.5N price advance up to 4 maximum units."],
        ["Exit position when price touches 10-day low (for longs) or 10-day high (for shorts).", "Never risk more than 1-2% of total account capital per unit."])
    add("liquidity-sweep-smc", "Smart Money Concepts (SMC) Liquidity Sweep", "Trading Strategies", "crosshair",
        "Detects institutional liquidity sweeps, Fair Value Gaps (FVG), and order blocks for precision sniper entries.",
        ["Identify obvious retail double tops/bottoms where stop-loss liquidity pools cluster.", "Detect liquidity sweeps (price pierces level with long wick and immediate rejection).", "Locate 3-candle Fair Value Gaps (FVG) created by aggressive displacement.", "Place limit orders at the 50% equilibrium level of the FVG with stop behind the swing wick."],
        ["Confirm trade setup aligns with higher-timeframe market structure.", "Target opposing liquidity pools for minimum 1:3 risk-to-reward ratio."])

    # Quantitative Backtesting & Evaluation (8)
    add("walk-forward-backtester", "Walk-Forward Optimization Engine", "Backtesting & Quant", "fast-forward",
        "Constructs rigorous walk-forward backtesting harnesses to eliminate overfitting and curve-fitting biases.",
        ["Partition historical price datasets into rolling In-Sample (train) and Out-of-Sample (test) windows.", "Optimize strategy parameters on In-Sample window using vectorization or event simulation.", "Evaluate best parameters on untouched Out-of-Sample window.", "Roll window forward and repeat across all historical market regimes."],
        ["Calculate Walk-Forward Efficiency (WFE = OOS Return / IS Return); reject strategies with WFE < 60%.", "Include trading fees, slippage, and swap/borrowing financing costs."])
    add("sharpe-sortino-metrics", "Risk-Adjusted Performance Metrics (Sharpe/Sortino)", "Backtesting & Quant", "award",
        "Calculates comprehensive risk-adjusted portfolio metrics: Sharpe Ratio, Sortino Ratio, Calmar Ratio, and Max Drawdown.",
        ["Calculate annualized return from strategy periodic equity curve.", "Compute Sharpe Ratio using risk-free rate and portfolio total standard deviation.", "Derive Sortino Ratio by penalizing only downside downside-deviation (harmful volatility).", "Calculate Calmar Ratio (Annualized Return / Maximum Historical Drawdown)."],
        ["Ensure sample size has at least 100+ trades for statistical significance.", "Highlight maximum drawdown duration and recovery time in days."])
    add("monte-carlo-equity-sim", "Monte Carlo Equity Curve Simulation", "Backtesting & Quant", "bar-chart",
        "Performs 10,000-run Monte Carlo simulations shuffling trade sequences to assess risk of ruin and maximum drawdown variance.",
        ["Extract historical trade return distribution (win rate, profit factor, R-multiples).", "Simulate 10,000 synthetic trading careers by randomly sampling trades with replacement.", "Calculate 95th and 99th percentile maximum equity drawdowns.", "Compute mathematical Probability of Ruin (capital dropping below 50% threshold)."],
        ["Discard strategies where 95th percentile drawdown exceeds risk tolerance.", "Assess strategy survivability during consecutive losing streaks."])
    add("slippage-commission-model", "Slippage & Commission Execution Modeling", "Backtesting & Quant", "dollar-sign",
        "Models realistic transaction costs, market impact slippage, maker/taker fee tiers, and exchange latency.",
        ["Incorporate exchange tiered fee schedules (e.g. 0.02% maker, 0.05% taker).", "Model quadratic market impact slippage based on trade size relative to order book depth.", "Simulate order execution latency (50-200ms delay between signal generation and fill).", "Compare gross strategy returns against net returns after all friction costs."],
        ["Never assume perfect fills at exact bar close prices.", "Verify that edge remains significantly positive after factoring 2x expected slippage."])
    add("benchmark-alpha-beta", "Capital Asset Pricing (Alpha & Beta Regression)", "Backtesting & Quant", "trending-up",
        "Calculates portfolio Alpha, Beta, R-squared, and Treynor ratio against benchmark market indices (SPY, QQQ, BTC).",
        ["Align strategy daily returns with benchmark market index returns.", "Run Ordinary Least Squares (OLS) regression between strategy returns and benchmark.", "Extract Beta (systematic market risk exposure) and Jensen's Alpha (excess manager skill).", "Calculate R-squared to determine percentage of variance explained by market moves."],
        ["High alpha with beta near zero indicates a true market-neutral edge.", "Audit strategy performance during historical market crash regimes."])
    add("regime-detection-hmm", "Hidden Markov Model (HMM) Market Regime Detector", "Backtesting & Quant", "git-branch",
        "Classifies market conditions into discrete regimes (Trending Bull, Trending Bear, Volatile Chop) using Gaussian HMM.",
        ["Extract feature vectors (log returns, ATR volatility, rolling volume) from price data.", "Fit Gaussian Hidden Markov Model (HMM) with 3 hidden latent states.", "Infer current market state probabilities using the Viterbi algorithm.", "Dynamically switch trading strategies: trend-following in State 1, mean-reversion in State 2, cash in State 3."],
        ["Avoid frequent state flipping by applying a minimum regime persistence threshold.", "Re-train HMM periodically on rolling window data."])
    add("tick-data-replay-engine", "L2 Tick Data Replay & Matching Engine", "Backtesting & Quant", "play",
        "Replays historical nanosecond Level-2 tick and trade order events through an in-memory limit order book matching engine.",
        ["Parse raw market tick data feeds (CSV, Parquet, or PCAP binary captures).", "Maintain in-memory bid/ask price ladders and queue priority positions.", "Match incoming simulated orders against historical book fills and depth updates.", "Log precise execution timestamps, fill quantities, and partial fill states."],
        ["Accurately track queue position (FIFO order priority) for resting limit orders.", "Handle order book cancellations and replacement events without state drift."])
    add("portfolio-rebalancer-opt", "Mean-Variance Portfolio Optimizer (Markowitz)", "Backtesting & Quant", "pie-chart",
        "Computes optimal asset allocation weights along the Efficient Frontier using Modern Portfolio Theory and quadratic programming.",
        ["Compute historical covariance matrix and expected returns across asset basket.", "Run quadratic programming solver maximizing Sharpe Ratio or minimizing variance.", "Apply real-world investment constraints (long-only, maximum 15% single asset weight).", "Generate periodic rebalancing trade lists to realign drift back to target weights."],
        ["Use shrinkage estimators (Ledoit-Wolf) for robust covariance matrix estimation.", "Account for rebalancing transaction costs and tax implications."])

    # Risk & Money Management (8)
    add("kelly-criterion-sizing", "Kelly Criterion Position Sizing", "Risk Management", "percent",
        "Calculates mathematically optimal position sizes using the Kelly Criterion formula with fractional safety multipliers.",
        ["Calculate strategy historical win probability (p) and win/loss ratio (b).", "Compute Full Kelly fraction: f* = (bp - q) / b, where q = 1 - p.", "Apply Fractional Kelly multiplier (Half Kelly 0.5x or Quarter Kelly 0.25x) to eliminate volatility drag.", "Clamp position size to account maximum risk cap (e.g. max 5% per trade)."],
        ["Never trade Full Kelly in real financial markets; estimation errors cause severe drawdowns.", "Recalculate win/loss metrics on rolling windows to adapt to shifting edge."])
    add("var-historical-simulation", "Value at Risk (VaR) & Expected Shortfall (CVaR)", "Risk Management", "shield-alert",
        "Measures portfolio maximum potential losses at 95% and 99% confidence intervals using historical simulation and parametric VaR.",
        ["Collect daily portfolio asset valuations across historical lookback period (e.g. 500 days).", "Compute 1-day percentage loss distribution from historical returns.", "Extract 95% and 99% Value at Risk (VaR) cutoff thresholds.", "Calculate Conditional VaR (CVaR / Expected Shortfall): average loss beyond the VaR threshold."],
        ["Report both 1-day and 10-day VaR to satisfy regulatory standards.", "Always perform stress testing simulating extreme Black Swan historical crises."])
    add("atr-trailing-stop", "ATR Volatility-Based Trailing Stop", "Risk Management", "sliders",
        "Calculates dynamic volatility-adjusted stop-loss and trailing take-profit levels using Average True Range (ATR).",
        ["Compute 14-period Average True Range (ATR) reflecting current market volatility.", "Place initial protective stop-loss at Entry Price - (2.5 * ATR) for long trades.", "Ratchet trailing stop upwards as price advances (Chandelier Exit); never move stop downwards.", "Automatically trigger market order exit when trailing stop level is breached."],
        ["Adapts automatically: wider stops in volatile markets, tighter stops in quiet markets.", "Prevents premature shakeouts from normal market noise."])
    add("drawdown-circuit-breaker", "Automated Account Drawdown Circuit Breaker", "Risk Management", "alert-triangle",
        "Implements strict capital preservation rules: daily loss limits, maximum account drawdown kill-switches, and risk reduction tiers.",
        ["Track intraday peak-to-trough account equity in real time.", "Enforce Daily Loss Limit (e.g. 3% loss): halt all new trading until next session.", "Enforce Maximum Portfolio Drawdown (e.g. 10% loss): liquidate all positions and trigger emergency alert.", "Apply dynamic position scaling: reduce risk per trade by 50% after 3 consecutive losses."],
        ["Hardcode circuit breakers into order execution gateway; cannot be overridden by discretionary impulse.", "Require cool-off period and formal strategy review before resuming."])
    add("correlation-matrix-risk", "Asset Correlation Matrix & Exposure Monitor", "Risk Management", "layers",
        "Monitors cross-asset portfolio correlation coefficients to eliminate hidden concentrated risk exposures.",
        ["Compute Pearson and Spearman correlation matrices across all currently held portfolio assets.", "Detect highly correlated clusters (correlation > 0.75) masquerading as diversified trades.", "Calculate aggregate beta-weighted market delta exposure.", "Issue rebalancing warnings when total portfolio directional exposure exceeds limits."],
        ["Remember correlations spike to 1.0 during systemic market panics.", "Hedge concentrated sector exposure using opposing ETF or futures contracts."])
    add("risk-of-ruin-calc", "Risk of Ruin Mathematical Simulator", "Risk Management", "target",
        "Calculates exact mathematical risk of ruin based on payoff ratio, win probability, and percentage risked per trade.",
        ["Model capital path as a random walk with drift using Perry or Naugame formulas.", "Compute probability of account equity reaching 0 or insolvency threshold.", "Demonstrate exponential rise in risk of ruin when risk per trade exceeds 2% of capital.", "Recommend optimal capital capitalization and leverage limits."],
        ["Keep mathematical risk of ruin strictly below 0.1% for institutional survival.", "Factor in skewness and kurtosis of financial return fat tails."])
    add("margin-liquidation-shield", "Margin & Leverage Liquidation Defense", "Risk Management", "lock",
        "Monitors maintenance margin ratios on leveraged futures and forex positions, preventing liquidation events.",
        ["Calculate real-time Initial Margin, Maintenance Margin, and Margin Ratio.", "Derive exact bankruptcy price and exchange liquidation trigger price.", "Set automated de-leveraging stop orders at 50% distance to liquidation price.", "Simulate interest borrowing costs and funding rates on open overnight positions."],
        ["Never trade with leverage exceeding 5-10x on volatile crypto or forex pairs.", "Maintain dedicated reserve collateral buffer in separate unencumbered wallet."])
    add("profit-factor-expectancy", "Mathematical Expectancy & Profit Factor", "Risk Management", "help-circle",
        "Calculates trade mathematical expectancy (E = (Win% * AvgWin) - (Loss% * AvgLoss)) and profit factor.",
        ["Sum gross profits and divide by absolute gross losses to derive Profit Factor.", "Calculate Average Expectancy per dollar risked (R-multiple expectancy).", "Verify that strategy possesses a statistically positive mathematical edge (E > 0.3R).", "Track edge decay across rolling 50-trade sample windows."],
        ["A strategy with 40% win rate can be highly profitable if payoff ratio is 3:1.", "Cease trading strategy if rolling expectancy drops below zero."])

    # Order Book & Market Microstructure (7)
    add("l2-orderbook-depth", "Level-2 Order Book Imbalance & Depth", "Market Microstructure", "database",
        "Parses live WebSocket L2 order book feeds, computing bid/ask depth imbalance ratios and liquidity clusters.",
        ["Connect to exchange WebSocket L2 order book snapshot and delta diff stream.", "Maintain sorted red-black tree or price ladder of bids and asks.", "Calculate Order Book Imbalance ratio: (Bid Volume - Ask Volume) / (Bid Volume + Ask Volume).", "Detect large resting limit order walls acting as support/resistance barriers."],
        ["Filter spoofed orders (large orders canceled right before price arrival).", "Focus on depth within 1-2% of mid-price for immediate price impact."])
    add("vwap-twap-execution", "TWAP & VWAP Algorithmic Order Slicer", "Market Microstructure", "clock",
        "Slices large institutional parent orders into small child orders executed via Time-Weighted Average Price (TWAP).",
        ["Divide total parent order size into N randomized child chunks across specified execution time window.", "Schedule child order releases at intervals with randomized jitter to prevent detection.", "Check current market spread and place passive limit orders at bid/ask before crossing spread.", "Monitor execution benchmark drift against market arrival price."],
        ["Randomize both time intervals and order slice sizes to prevent predatory HFT front-running.", "Pause slicing if market volatility expands beyond threshold."])
    add("market-making-spread", "Bid-Ask Spread Capture Market Making", "Market Microstructure", "maximize",
        "Implements Avellaneda-Stoikov market making models, quoting two-sided bid/ask spreads while managing inventory risk.",
        ["Calculate asset reservation price adjusting for inventory risk aversion: r(s, q, t) = s - q*γ*σ²*(T-t).", "Compute optimal bid-ask spread based on order arrival intensity and market volatility.", "Place limit buy order at bid quote and limit sell order at ask quote simultaneously.", "Dynamically skew quotes lower when inventory is long to incentivize rebalancing."],
        ["Cancel and update quotes within sub-millisecond latency when mid-price jumps.", "Manage adverse selection risk: toxic flow from informed traders."])
    add("iceberg-order-detector", "Iceberg & Hidden Order Detection", "Market Microstructure", "search",
        "Detects hidden institutional iceberg orders on Level-2 order book feeds by tracking volume replenishment at price levels.",
        ["Monitor print volume on trade tape matching a static bid or ask price level.", "Compare cumulative traded volume at price level against visible displayed depth.", "Flag iceberg order when traded volume significantly exceeds visible displayed size.", "Ride momentum behind iceberg buyer or trade against exhausted iceberg seller."],
        ["Commonly used by institutions to accumulate large positions without tipping off market.", "Track order book replenishment speed to gauge institutional aggression."])
    add("market-impact-estimator", "Almgren-Chriss Optimal Execution & Impact", "Market Microstructure", "cpu",
        "Estimates temporary and permanent market impact of large trade orders using the Almgren-Chriss framework.",
        ["Calculate temporary market impact (liquidity consumption cost during trade execution).", "Estimate permanent market impact (information leakage moving mid-price permanently).", "Compute optimal trading trajectory balancing market impact against price volatility risk.", "Generate expected transaction cost analysis (TCA) pre-trade report."],
        ["Slower execution reduces market impact but increases market risk.", "Calibrate impact parameters using historical proprietary execution logs."])
    add("funding-rate-arbitrage", "Crypto Perpetual Funding Rate Arbitrage", "Market Microstructure", "refresh-cw",
        "Executes delta-neutral cash-and-carry arbitrage capturing crypto perpetual swap funding rates.",
        ["Monitor annualized funding rates across major exchanges (Binance, Bybit, OKX).", "When funding rate is heavily positive (longs pay shorts), buy spot asset and open equal short perpetual.", "Hold position perfectly delta-neutral while collecting funding payments every 8 hours.", "Unwind spot and perp positions when funding rate normalizes or turns negative."],
        ["Factor in spot withdrawal fees, perp trading fees, and slippage on both legs.", "Monitor spot-perp basis spread to capture additional basis convergence."])
    add("cross-exchange-arbitrage", "Cross-Exchange Latency Arbitrage", "Market Microstructure", "zap",
        "Detects and exploits instantaneous price discrepancies for the same asset across fragmented liquidity venues.",
        ["Stream live ticker and top-of-book quotes from multiple exchanges via low-latency WebSockets.", "Detect arbitrage condition: Exchange A Bid > Exchange B Ask + Fees + Slippage.", "Execute simultaneous IOC (Immediate-or-Cancel) orders on both venues.", "Rebalance inventory across exchanges using automated crypto transfers or credit lines."],
        ["Requires co-located servers and sub-millisecond execution infrastructure.", "Factor in exchange transfer times and withdrawal fees when calculating net edge."])

    # Options & Derivatives (5)
    add("black-scholes-pricer", "Black-Scholes Option Pricing Engine", "Options & Derivatives", "calculator",
        "Prices European Call and Put options and computes Black-Scholes Greeks (Delta, Gamma, Theta, Vega, Rho).",
        ["Implement cumulative normal distribution function and d1/d2 equations.", "Compute theoretical Call and Put option prices given Spot, Strike, Time to Expiry, Rate, and Volatility.", "Calculate Delta (price sensitivity) and Gamma (delta acceleration).", "Compute Theta (daily time decay) and Vega (volatility sensitivity per 1% change)."],
        ["Options are decaying assets; monitor theta decay as expiration approaches.", "Verify put-call parity relationship: Call - Put = Spot - Strike * e^(-rT)."])
    add("implied-volatility-surface", "Implied Volatility Surface & Newton-Raphson", "Options & Derivatives", "trending-up",
        "Extracts Implied Volatility (IV) from observed market option prices using the Newton-Raphson numerical solver.",
        ["Collect market bid/ask quotes across option strikes and expiration dates.", "Implement Newton-Raphson root-finding algorithm inverting Black-Scholes formula for volatility.", "Interpolate IV smiles across strike space and term structure across expiries.", "Construct 3D Implied Volatility Surface visualizer highlighting volatility skew."],
        ["High volatility skew indicates heavy institutional demand for downside out-of-the-money puts.", "Handle deep in-the-money options where Vega approaches zero with bisection method."])
    add("iron-condor-strategy", "Iron Condor & Delta-Neutral Options", "Options & Derivatives", "shield",
        "Constructs defined-risk delta-neutral option spread strategies (Iron Condor, Iron Butterfly) for range-bound markets.",
        ["Sell OTM Call and buy further OTM Call (Bear Call Credit Spread).", "Sell OTM Put and buy further OTM Put (Bull Put Credit Spread).", "Collect net credit premium upfront; calculate maximum profit and maximum loss.", "Manage position: close or roll wings if price breaches either short strike threshold."],
        ["Execute when Implied Volatility Rank (IV Rank) is high (>50) to sell expensive premium.", "Target 30-45 Days to Expiration (DTE) to capture optimal theta decay curve."])
    add("delta-gamma-hedging", "Dynamic Delta & Gamma Hedging Engine", "Options & Derivatives", "sliders",
        "Maintains delta-neutral and gamma-hedged market maker books by rebalancing underlying asset positions.",
        ["Aggregate net Delta across all open call and put options in the derivatives book.", "Compute required underlying stock/futures shares to offset net Delta to zero.", "Calculate portfolio Gamma to assess how rapidly Delta will drift as price moves.", "Rebalance hedge dynamically when underlying price moves beyond re-hedging bands."],
        ["Balancing gamma risk requires more frequent re-hedging in volatile markets.", "Incorporate transaction costs into optimal re-hedging frequency thresholds."])
    add("covered-call-yield", "Covered Call & Cash-Secured Put Income", "Options & Derivatives", "dollar-sign",
        "Designs automated systematic options income strategies: Covered Calls and the Options Wheel strategy.",
        ["Hold 100 shares of underlying quality asset and sell 30-delta Out-of-the-Money (OTM) monthly call.", "Collect option premium income boosting baseline holding yield.", "If assigned at expiration, sell cash-secured puts below market price to re-acquire shares at a discount.", "Track annualized yield and downside breakeven price buffer."],
        ["Avoid selling covered calls on high-volatility meme stocks with unpredictable binary events.", "Roll calls out in time and up in strike if underlying stock surges violently."])

    # Additional Crypto, DeFi & Quant Skills (7 to complete 45)
    add("crypto-uniswap-v3-math", "Uniswap V3 Concentrated Liquidity Math", "Crypto & DeFi", "repeat",
        "Calculates concentrated liquidity tick ranges, fee APR, and impermanent loss on Uniswap V3 pools.",
        ["Compute square root price ratios (sqrtPriceX96) and tick indices.", "Determine optimal narrow price range boundaries based on asset volatility.", "Calculate expected trading fee APR based on pool volume-to-liquidity ratio.", "Model impermanent loss against holding 50/50 spot."],
        ["Narrow ranges yield higher fee APR but suffer higher impermanent loss when price trends out of range.", "Monitor pool volume depth to ensure sufficient trading turnover."])
    add("mev-sandwich-detector", "Mempool MEV & Sandwich Attack Defense", "Crypto & DeFi", "shield-alert",
        "Detects pending DEX transactions in the Ethereum mempool vulnerable to front-running and sandwich attacks.",
        ["Inspect pending mempool transactions targeting Uniswap/SushiSwap routers.", "Simulate slippage tolerance and compute maximum extractable front-run profit.", "Route transactions through private mempools (Flashbots Protect, MEV-Blocker).", "Set tight slippage limits (<0.5%) to prevent sandwich attack profitability."],
        ["Never submit large swaps with default 2-5% slippage on public mempools.", "Use commit-reveal schemes for on-chain auctions."])
    add("defi-yield-farming-optimizer", "DeFi Yield Farming & APY Optimizer", "Crypto & DeFi", "trending-up",
        "Evaluates DeFi liquidity pool yields across Aave, Curve, and Compound, adjusting for smart contract risk and gas.",
        ["Aggregate supply APY, borrow APY, and governance token reward rates across protocols.", "Deduct Ethereum L1/L2 gas transaction costs from net projected yield.", "Audit protocol Total Value Locked (TVL) and smart contract audit history.", "Calculate break-even investment timeframe to overcome entry/exit transaction fees."],
        ["Beware of unsustainable 1000%+ APYs driven by hyper-inflationary reward tokens.", "Diversify deposits across multiple battle-tested blue-chip protocols."])
    add("forex-triangular-arb", "Triangular Forex Currency Arbitrage", "Market Microstructure", "shuffle",
        "Identifies and calculates instantaneous triangular currency arbitrage loops across cross-currency FX pairs.",
        ["Stream live quotes for Currency Trio: e.g. EUR/USD, GBP/USD, and EUR/GBP.", "Compute cross-rate product: Rate(A/B) * Rate(B/C) * Rate(C/A).", "Detect discrepancy where cross-rate deviates from 1.0 by more than spread costs.", "Execute rapid 3-leg trade sequence simultaneously to lock in risk-free profit."],
        ["Account for bid-ask spreads on all three legs simultaneously.", "Requires direct ECN/FIX protocol market access for viable execution."])
    add("sentiment-news-nlp", "Financial News NLP Sentiment Analyzer", "Trading Strategies", "file-text",
        "Extracts market sentiment polarity and impact scores from financial news headlines and earnings releases.",
        ["Ingest real-time financial news feeds (Reuters, Bloomberg, PR Newswire).", "Tokenize and score text using fine-tuned FinBERT financial sentiment model.", "Compute rolling 24-hour sentiment momentum index.", "Correlate sentiment spikes with short-term price volatility expansions."],
        ["Watch for contradictory headline nuances that trip up simple keyword matchers.", "Combine sentiment scores with technical price action for confirmation."])
    add("fibonacci-retracement-bot", "Fibonacci Retracement & Confluence Bot", "Trading Strategies", "maximize-2",
        "Calculates Fibonacci retracement levels (0.382, 0.5, 0.618 golden ratio) and identifies multi-indicator confluence zones.",
        ["Locate significant swing low and swing high pivot points.", "Compute key Fibonacci retracement levels: 23.6%, 38.2%, 50%, 61.8%, 78.6%.", "Scan for structural confluence where Fibonacci level aligns with previous support/resistance or moving averages.", "Generate entry trigger when price forms rejection candlestick at the 61.8% Golden Pocket."],
        ["Confluence of 2+ indicators significantly elevates trade win probability.", "Place stop-loss beyond the 78.6% retracement level."])
    add("vwap-bands-mean-reversion", "Intraday VWAP Band Reversal Scalper", "Trading Strategies", "clock",
        "Scalps short-term mean-reversion trades when price reaches extreme 2nd or 3rd standard deviation VWAP bands.",
        ["Calculate real-time intraday VWAP with 1st, 2nd, and 3rd standard deviation bands.", "Detect overextension when price touches the outer 2.5 or 3.0 standard deviation band.", "Wait for 1-minute candlestick reversal confirmation with volume climax.", "Enter scalp targeting mean reversion back to the central VWAP line."],
        ["Strictly avoid mean-reversion trades during powerful catalyst trend days.", "Set tight stop-loss immediately outside the extreme wick."])

    return skills
