"""
Design & Creative Skills (45 Skills)
"""

def get_design_skills():
    skills = []

    def add(id, name, category, icon, description, steps, best_practices):
        prompt = (
            f"You are operating under the /{id} specialized directive ({name} - Design & Creative / {category}).\n\n"
            f"### Objective:\n{description}\n\n"
            f"### Standard Operating Procedure:\n" +
            "\n".join(f"{i+1}. {s}" for i, s in enumerate(steps)) + "\n\n"
            f"### Best Practices & Quality Standards:\n" +
            "\n".join(f"- {bp}" for bp in best_practices) + "\n\n"
            "Execute this workflow with extreme visual and aesthetic polish, adhering strictly to design token precision."
        )
        skills.append({
            "id": id,
            "name": name,
            "command": f"/{id}",
            "sector": "Design & Creative",
            "category": category,
            "icon": icon,
            "description": description,
            "prompt_template": prompt
        })

    # UI/UX Design Systems (8)
    add("design-token-tokens", "Design Token Architecture", "UI/UX Systems", "palette",
        "Engineers scalable design token architectures (colors, typography, spacing, elevation) in W3C DTCG format.",
        ["Define semantic token tiers (Global, Semantic, Component-specific) in JSON format.", "Establish high-contrast dark and light theme token pairings.", "Export tokens automatically to CSS variables, Tailwind config, and iOS/Android constants.", "Validate token naming consistency and contrast ratios."],
        ["Never use hardcoded hex values in component stylesheets; reference semantic tokens.", "Maintain minimum WCAG 2.2 AA (4.5:1) and AAA (7:1) contrast."])
    add("atomic-component-system", "Atomic Design Component Library", "UI/UX Systems", "component",
        "Builds comprehensive component hierarchies adhering to Atomic Design principles (Atoms, Molecules, Organisms).",
        ["Scaffold primitive atoms (Buttons, Inputs, Badges, Icons) with strict prop contracts.", "Combine atoms into reusable molecules (SearchBars, FormGroups, Dropdowns).", "Assemble complex organisms (Headers, Tables, Dashboards) with slots.", "Write Storybook stories documenting all variant permutations."],
        ["Keep atoms stateless and pure wherever feasible.", "Expose accessible keyboard navigation for all interactive molecules."])
    add("dark-mode-amoled", "Dark Mode & AMOLED Ergonomics", "UI/UX Systems", "moon",
        "Crafts eye-friendly AMOLED dark theme styling with subtle neutral borders, luminous accents, and reduced eye strain.",
        ["Set true black (#000000) base with subtle surface elevation (#09090b, #121215).", "Use 1px low-opacity borders (rgba(255,255,255,0.08)) to delineate cards without visual clutter.", "Tune text hierarchies with zinc/slate scales (#f4f4f5 primary, #a1a1aa secondary, #71717a muted).", "Test in dark environments to eliminate glare and harsh high-contrast white blurs."],
        ["Avoid pure white text (#ffffff) on large body areas to reduce halation.", "Add smooth transition: background-color 0.2s ease on theme toggles."])
    add("fluid-typography-scale", "Fluid Typography & Spacing Scale", "UI/UX Systems", "type",
        "Constructs mathematically harmonious fluid typography and spacing systems using CSS clamp() and modular scales.",
        ["Select modular ratio (e.g., Major Third 1.25 or Perfect Fourth 1.333).", "Generate fluid font size equations with clamp(min, preferred, max).", "Build proportional line-height and letter-spacing scales for body and display headings.", "Implement responsive fluid container padding and grid gaps."],
        ["Test zoom scaling up to 200% without horizontal text clipping.", "Keep body text line length between 50-75 characters for optimal readability."])
    add("glassmorphism-backdrop", "Modern Glassmorphism & Liquid Glass", "UI/UX Systems", "droplet",
        "Engineers frosted glass cards, navigation bars, and modals with backdrop-filter blur and luminous edge reflections.",
        ["Configure backdrop-filter: blur(16px) with translucent background tints (rgba(18, 18, 21, 0.7)).", "Add subtle top-edge highlight border (border-top: 1px solid rgba(255, 255, 255, 0.15)).", "Simulate soft diffused ambient lighting with multi-layered box-shadows.", "Provide solid background fallbacks for browsers lacking backdrop-filter support."],
        ["Never place unreadable low-contrast text over busy photographic glass backdrops.", "Monitor GPU rendering performance; avoid blurring large full-page overlays on low-end devices."])
    add("empty-state-illustrator", "Engaging Empty State Design", "UI/UX Systems", "compass",
        "Designs delightful, actionable empty state screens with contextual SVG illustrations and clear calls-to-action.",
        ["Analyze user journey context (first run, zero search results, cleared inbox).", "Craft minimalist monochromatic vector SVGs conveying the empty state concept.", "Write empathetic, concise headline copy with supportive instructional body text.", "Provide a primary action button encouraging immediate recovery (e.g., 'Create Your First Item')."],
        ["Never leave users stranded with a blank white screen.", "Offer helpful suggested queries or quick starter templates."])
    add("form-ux-microcopy", "High-Converting Form UX & Validation", "UI/UX Systems", "check-square",
        "Optimizes form completion rates with inline real-time validation, floating labels, and friction-reducing microcopy.",
        ["Implement instant inline validation with positive reinforcement (green checkmarks).", "Write clear, human error messages explaining exactly how to fix the input.", "Use inputmode and autocomplete attributes to optimize mobile virtual keyboards.", "Break complex multi-field inputs into intuitive step-by-step progress wizards."],
        ["Do not validate fields before the user has finished typing (validate on blur or debounce).", "Preserve user-entered input data during validation error recovery."])
    add("data-table-ux", "Dense Data Table & Grid UX", "UI/UX Systems", "table",
        "Engineers high-density financial and analytical data tables with column sorting, filtering, and sticky headers.",
        ["Implement sticky table header and frozen first column during horizontal scrolling.", "Provide multi-column sorting indicators with ascending/descending/reset states.", "Add row selection checkboxes, bulk actions bar, and column visibility toggles.", "Use monospace tabular figures (font-variant-numeric: tabular-nums) for monetary alignments."],
        ["Right-align numbers and currency; left-align text and names.", "Provide keyboard navigation (arrow keys) across grid cells."])

    # Figma to Code & Vector Systems (7)
    add("figma-tokens-to-tailwind", "Figma Design Tokens to Tailwind", "Figma Integration", "figma",
        "Translates Figma variables and design tokens into production-ready Tailwind CSS configurations and CSS variables.",
        ["Extract Figma variable collections (Colors, Radii, Spacing, Typography).", "Map Figma semantic aliases to clean kebab-case CSS custom properties.", "Generate tailwind.config.js extending theme colors and typography.", "Verify parity between Figma inspect view and browser rendering."],
        ["Automate token synchronization via Figma REST API or Tokens Studio plugin.", "Ensure dark mode tokens map to matching semantic variable names."])
    add("figma-autolayout-css", "Figma Auto-Layout to CSS Flex/Grid", "Figma Integration", "layout",
        "Converts Figma Auto-Layout frames into responsive CSS Flexbox and CSS Grid markup with zero layout shift.",
        ["Translate Figma direction (Vertical/Horizontal) to flex-direction: column/row.", "Map Figma hug/fill/fixed sizing to flex-grow, flex-shrink, and max-width.", "Convert item spacing and padding values to gap and padding CSS utilities.", "Implement responsive media queries or container queries for mobile screen adaptations."],
        ["Avoid absolute positioning where auto-layout flexbox can achieve the layout.", "Preserve semantic HTML tags (nav, section, article) instead of generic div soup."])
    add("svg-icon-sprite-system", "Optimized SVG Icon Sprite System", "Vector & Icons", "image",
        "Builds high-performance SVG sprite sheets and icon systems with currentColor inheritance and SVGO optimization.",
        ["Sanitize and optimize raw SVG files using SVGO, stripping metadata and unnecessary groups.", "Assemble icons into a single SVG <defs><symbol> sprite sheet or inline React components.", "Set fill='currentColor' and stroke='currentColor' for effortless CSS color theming.", "Provide width, height, and aria-hidden='true' attributes for accessibility."],
        ["Never embed raster images (PNG, JPEG) inside SVG icons.", "Ensure all icons are aligned on a consistent pixel grid (e.g. 16x16, 24x24)."])
    add("vector-logo-branding", "SVG Vector Logo & Brand Assets", "Vector & Icons", "award",
        "Generates scalable vector brand logos, favicons, app icons, and social banner templates.",
        ["Draft geometric vector logomarks with clean Bézier curves and symmetry.", "Export responsive favicon packages (favicon.ico, apple-touch-icon.png, 192x192, 512x512).", "Design OpenGraph social preview images (1200x630px) with brand typography.", "Create brand style guide documentation covering color palettes and clear space rules."],
        ["Verify logo legibility at small sizes (16x16 favicon).", "Deliver vectors in EPS, SVG, and high-resolution transparent PNG."])
    add("css-pattern-backgrounds", "CSS Geometric Patterns & Gradients", "Vector & Icons", "grid",
        "Creates lightweight CSS geometric patterns, dot matrices, and mesh gradients with zero image HTTP requests.",
        ["Craft subtle dot grids using radial-gradient with background-size.", "Build isometric line grids and diagonal stripes with repeating-linear-gradient.", "Create organic fluid mesh gradients using overlapping blurred color blobs.", "Ensure subtle opacity so patterns enhance content without distracting readability."],
        ["Use pure CSS instead of heavy raster background images to improve load speed.", "Test pattern appearance in both dark and light theme palettes."])
    add("responsive-image-srcset", "Responsive Image Art Direction (srcset/AVIF)", "Vector & Icons", "camera",
        "Optimizes web image delivery with responsive srcset, AVIF/WebP formats, art direction, and lazy loading.",
        ["Generate responsive image variants across common screen widths (640w, 1024w, 1440w).", "Implement HTML5 <picture> element serving modern AVIF, WebP, with PNG/JPEG fallbacks.", "Define sizes attribute matching actual layout container width.", "Apply loading='lazy' and decoding='async' with explicit width/height to eliminate CLS."],
        ["Always include width and height aspect ratio attributes to prevent layout shifts.", "Compress images with modern tools to maintain quality under 100KB."])
    add("accessible-color-palette", "Accessible Color Palette Generator", "Vector & Icons", "sun",
        "Generates mathematically verified, perceptually uniform color palettes (OKLCH) with guaranteed WCAG contrast.",
        ["Construct base hue scales using OKLCH color space for perceptual uniformity.", "Generate 10-shade tonal scales (50 through 900) with calibrated luminance steps.", "Calculate precise APCA and WCAG 2.2 contrast ratios against background surfaces.", "Assign functional semantic roles (Success, Warning, Danger, Info, Neutral)."],
        ["Avoid relying solely on color to convey status; pair with icons or text labels.", "Simulate color vision deficiencies (Protanopia, Deuteranopia, Tritanopia)."])

    # 3D Graphics & WebGL (8)
    add("threejs-scene-init", "Three.js 3D Scene Initialization", "3D & WebGL", "box",
        "Sets up high-performance Three.js 3D scenes with responsive canvas resizing, camera controls, and lighting.",
        ["Instantiate WebGLRenderer with antialias, alpha, and powerPreference: 'high-performance'.", "Configure PerspectiveCamera with optimal Field of View (FOV) and frustum clipping planes.", "Set up ambient, directional, and point lighting with soft shadow mapping.", "Add OrbitControls with smooth damping and zoom constraints."],
        ["Handle window resize events updating camera aspect ratio and renderer pixel ratio.", "Dispose geometries, materials, and textures when destroying 3D scenes to prevent memory leaks."])
    add("gltf-model-loader", "GLTF/GLB 3D Model Loading & Optimization", "3D & WebGL", "package",
        "Loads, caches, and optimizes GLTF/GLB 3D assets with Draco mesh compression and PBR materials.",
        ["Load compressed models using GLTFLoader and DRACOLoader.", "Traverse scene meshes to enable castShadow and receiveShadow.", "Apply Physically Based Rendering (PBR) materials with roughness and metalness maps.", "Implement progressive loading progress indicators for large 3D files."],
        ["Compress 3D models using gltf-transform and KTX2 texture basis compression.", "Center model bounding box and normalize scale upon loading."])
    add("glsl-custom-shaders", "Custom GLSL Shader Engineering", "3D & WebGL", "flame",
        "Writes custom WebGL vertex and fragment shaders in GLSL for realistic water, holograms, and wave distortions.",
        ["Write GLSL vertex shader computing vertex displacement based on noise and time.", "Implement fragment shader computing procedural colors, Fresnel rim lighting, and alpha transparency.", "Pass dynamic uniform variables (uTime, uResolution, uMouse) from JavaScript.", "Handle devicePixelRatio and floating point precision qualifiers (precision highp float;)."],
        ["Keep mathematical calculations in vertex shader whenever possible to save GPU fill rate.", "Test shader compilation across mobile and integrated GPU chipsets."])
    add("particle-system-gpu", "GPU Particle Systems (InstancedMesh)", "3D & WebGL", "sparkles",
        "Builds interactive 100k+ particle systems and point clouds using Three.js InstancedMesh and BufferGeometry.",
        ["Create Float32BufferAttribute storing position, velocity, scale, and color per particle.", "Use InstancedMesh with 4x4 transform matrices for high-throughput single-draw-call rendering.", "Animate particle lifecycles, gravity, and turbulence in an animation loop.", "Implement raycasting or mouse attractor force fields interacting with particles."],
        ["Avoid instantiating individual Mesh objects for particles; always use InstancedMesh or Points.", "Use texture atlas for particle sprites to avoid switching textures."])
    add("post-processing-bloom", "Three.js Post-Processing & Bloom FX", "3D & WebGL", "sun",
        "Implements cinematic post-processing pipelines with EffectComposer: UnrealBloom, depth of field, and chromatic aberration.",
        ["Setup EffectComposer and RenderPass capturing raw scene output.", "Add UnrealBloomPass with calibrated threshold, strength, and radius.", "Implement Selective Bloom using scene layers to isolate glowing objects from background.", "Add SMAAPass or FXAAPass anti-aliasing to smooth post-processed jagged edges."],
        ["Clamp bloom intensity to prevent blinding white overexposure.", "Provide a low-performance toggle disabling heavy post-processing on mobile devices."])
    add("camera-animation-timeline", "Cinematic 3D Camera Path Animation", "3D & WebGL", "video",
        "Choreographs smooth cinematic 3D camera animations along Spline curves synchronized with page scrolling.",
        ["Define CatmullRomCurve3 path passing through key architectural waypoints.", "Bind scroll position or GSAP timeline to curve parameter t (0.0 to 1.0).", "Update camera position and lookAt target smoothly using vector lerp interpolation.", "Add camera shake or subtle inertia damping on scroll halt."],
        ["Use quaternion slerp for seamless rotation without gimbal lock.", "Ensure user can still freely look around with interactive orbit controls when paused."])
    add("webgl-canvas-fallback", "WebGL Feature Detection & Graceful Fallbacks", "3D & WebGL", "help-circle",
        "Detects WebGL/WebGPU hardware support and provides animated 2D Canvas or SVG fallbacks on unsupported devices.",
        ["Check WebGL rendering context availability (canvas.getContext('webgl2')).", "Detect major GPU capabilities and maximum texture size.", "Render high-fidelity interactive 3D when WebGL is supported.", "Fallback gracefully to animated 2D SVG or pre-rendered video loops when WebGL fails."],
        ["Display non-intrusive status alerts when WebGL hardware acceleration is disabled.", "Catch WebGL context lost events (webglcontextlost) and restore scene automatically."])
    add("interactive-3d-product", "Interactive 3D Product Configurator", "3D & WebGL", "shopping-bag",
        "Engineers interactive e-commerce 3D product visualizers with material variant switching, annotations, and exploded views.",
        ["Load 3D product assembly with named sub-meshes and components.", "Implement 1-click material switching (leather, matte, metallic, wood) with PBR textures.", "Place interactive 3D hotspot annotation markers attached to world coordinates.", "Animate exploded view disassembly showing internal engineered components."],
        ["Preload texture variants to prevent visible pop-in during material swaps.", "Capture and export high-resolution product snapshot renders to PNG."])

    # Motion Design & Micro-interactions (7)
    add("framer-motion-gestures", "Framer Motion Gestures & Layouts", "Motion & Animation", "activity",
        "Builds fluid micro-interactions, drag gestures, and layout morphing animations with Framer Motion in React.",
        ["Implement whileHover, whileTap, and whileFocus spring gesture animations.", "Use layout and layoutId for seamless shared element morphing transitions.", "Configure AnimatePresence with mode='wait' for clean exit animations.", "Structure staggerChildren variants for coordinated list item entrances."],
        ["Use spring physics (stiffness, damping) instead of linear durations for natural feel.", "Respect prefers-reduced-motion to disable intense movement for sensitive users."])
    add("css-micro-interactions", "CSS Keyframe Micro-Interactions", "Motion & Animation", "zap",
        "Engineers lightweight 60fps CSS button hover states, pulsing badges, ripple effects, and heart toggle animations.",
        ["Build button click ripple effects using CSS radial gradients and transform scale.", "Create pulsing status badges using @keyframes with opacity and box-shadow rings.", "Design toggle switch transitions using CSS transform: translateX().", "Optimize animations to strictly touch transform and opacity to prevent browser repaints."],
        ["Never animate layout-triggering properties (width, height, top, margin) on hover.", "Keep micro-interaction durations under 250ms for snappy, responsive feel."])
    add("page-transition-orchestrator", "Page Transition & Route Choreography", "Motion & Animation", "git-commit",
        "Choreographs seamless full-page transitions, shared header continuity, and curtain reveals between router views.",
        ["Intercept router navigation events to trigger page exit choreography.", "Display subtle top-edge loading progress bar or animated brand spinner.", "Reveal new route content with staggered fade-in and subtle vertical translation.", "Preserve scroll positions when navigating back to previous list views."],
        ["Keep page transitions under 300ms to avoid impeding navigation velocity.", "Handle rapid successive clicks without breaking transition states."])
    add("lottie-vector-animation", "Lottie Vector Animation Integration", "Motion & Animation", "film",
        "Integrates lightweight JSON vector animations with Airbnb Lottie, controlling playback, speed, and triggers.",
        ["Load Lottie JSON animations with dotlottie-player or lottie-web.", "Trigger playback based on scroll position, hover, or click events.", "Control dynamic segment playback (playSegments) based on application state.", "Customize animation color layers dynamically by manipulating JSON fill tokens."],
        ["Use dotLottie (.lottie) compressed format for 70% smaller asset payloads.", "Pause off-screen Lottie animations using IntersectionObserver to conserve battery."])
    add("parallax-scroll-choreography", "Parallax Scrolling & ScrollTrigger", "Motion & Animation", "trending-up",
        "Builds engaging storytelling parallax landing pages with GSAP ScrollTrigger and differential layer velocities.",
        ["Structure background, midground, and foreground visual layers with distinct z-index.", "Bind layer vertical translation to scroll distance using GSAP ScrollTrigger.", "Implement scrub smoothing to eliminate jitter during rapid mousewheel flicking.", "Pin presentation cards while animating content changes sequentially."],
        ["Disable parallax effects completely on mobile touch devices to preserve scrolling ergonomics.", "Test performance with GPU memory profiler to avoid composite layer thrashing."])
    add("skeleton-screen-shimmer", "Skeleton Loading Shimmer Screens", "Motion & Animation", "loader",
        "Creates realistic skeleton loading placeholder screens matching final layout typography and card geometries.",
        ["Design placeholder boxes mirroring exact height and margins of text and cards.", "Add animated horizontal linear gradient shimmer sweep (@keyframes shimmer).", "Fade skeleton placeholders smoothly into actual loaded data.", "Ensure layout dimensions do not jump or cause Cumulative Layout Shift (CLS) on data arrival."],
        ["Match skeleton shape proportions to actual content (round for avatars, lines for text).", "Keep shimmer animation duration around 1.5s for calm perceived waiting time."])
    add("scroll-driven-animations", "CSS Scroll-Driven Animations API", "Motion & Animation", "arrow-down",
        "Leverages native modern CSS Scroll-Driven Animations (animation-timeline: scroll()) without JavaScript dependencies.",
        ["Define scroll-driven progress timeline on document body or container.", "Bind reading progress bar width to scroll timeline with scaleX(0) to scaleX(1).", "Animate image reveal and zoom effects using view() timelines on element intersection.", "Provide fallback styles for browsers lacking CSS scroll-timeline support."],
        ["Zero JavaScript overhead; run entirely on the browser compositor thread.", "Verify smooth 120Hz display refresh rates."])

    # Modern Layouts & Visuals (8)
    add("bento-box-grid", "Bento Box Dashboard Grid Layout", "Modern Layouts", "grid",
        "Architects modern high-converting Bento Box grid layouts with variable cell spans and interactive cards.",
        ["Construct responsive CSS Grid with repeat(auto-fit, minmax(280px, 1fr)).", "Assign strategic column and row spans (col-span-2, row-span-2) for hero features.", "Incorporate rich visual cards (charts, mini-widgets, code snippets, metrics) into bento cells.", "Maintain consistent internal card padding, subtle borders, and rounded corners."],
        ["Ensure mobile view gracefully stacks cells into a single cohesive column.", "Use subtle hover tilt or glow effects to make bento cards feel tactile."])
    add("masonry-layout-engine", "Dynamic Masonry Wall Layout", "Modern Layouts", "columns",
        "Builds Pinterest-style dynamic masonry grid layouts accommodating heterogeneous card heights without gaps.",
        ["Calculate optimal column counts based on viewport container width.", "Distribute item cards into shortest available column using greedy height algorithm.", "Support infinite scrolling with append-only reflows.", "Animate newly added masonry cards with spring entrance transitions."],
        ["Pre-calculate image aspect ratios to reserve vertical space before image download.", "Debounce resize recalculations to prevent layout thrashing."])
    add("split-screen-hero", "Split-Screen Hero Conversion Section", "Modern Layouts", "minimize-2",
        "Engineers high-impact split-screen hero sections: punchy value proposition left, interactive demo/visual right.",
        ["Structure 50/50 responsive split layout collapsing cleanly on mobile viewports.", "Left pane: Compelling H1 heading, value bullets, social proof badges, and primary CTA.", "Right pane: Interactive live code editor, product preview mockup, or video demo.", "Add subtle ambient gradient spotlight under the interactive demo container."],
        ["Ensure primary CTA button is visible above the fold on standard laptop screens.", "Keep left-side copy tight and scannable within 5 seconds."])
    add("pricing-table-matrix", "SaaS Tiered Pricing Table & Matrix", "Modern Layouts", "dollar-sign",
        "Designs psychological high-converting tiered SaaS pricing tables with monthly/annual billing toggle.",
        ["Build 3-4 tier pricing cards (Starter, Pro, Enterprise) with highlighted 'Most Popular' badge.", "Implement interactive Monthly/Annual billing switcher with 'Save 20%' incentive badge.", "Provide collapsible feature comparison matrix with checkmark and tooltip explanations.", "Highlight Enterprise tier with 'Contact Sales' custom onboarding button."],
        ["Make the recommended tier visually prominent with elevated border and accent glow.", "Ensure annual price savings are clearly calculated and displayed."])
    add("generative-canvas-art", "Generative Canvas Abstract Art", "Generative UI", "feather",
        "Generates mathematical generative art, Perlin noise flow fields, and Voronoi diagrams on HTML5 Canvas.",
        ["Implement Perlin or Simplex noise algorithms generating organic 2D vector flow fields.", "Spawn thousands of autonomous particle tracers following noise angle gradients.", "Render transparent color-blended particle trajectories onto persistent canvas buffer.", "Allow user to randomize seeds and export high-res artwork to PNG/SVG."],
        ["Use typed arrays for particle coordinate storage to maximize frame rates.", "Cap canvas pixel density on mobile to prevent excessive GPU fill."])
    add("interactive-chartjs-suite", "Interactive Financial & Metric Charts", "Generative UI", "trending-up",
        "Constructs interactive line, candlestick, radar, and bar charts using Chart.js or Recharts with dark themes.",
        ["Initialize chart instances with custom AMOLED palettes and grid color styling.", "Configure candlestick data formats (Open, High, Low, Close, Volume) with green/red bars.", "Implement custom HTML hover tooltips displaying formatted values and dates.", "Enable chart zoom, pan, and dynamic time-interval toggles (1D, 1W, 1M, 1Y)."],
        ["Format large numbers with compact notation ($1.2M, 450K).", "Smooth trend lines using cubic interpolation (tension: 0.3)."])
    add("mermaid-diagram-generator", "Mermaid Architecture & Workflow Generator", "Generative UI", "share-2",
        "Generates precise Mermaid.js diagram code (flowchart TD, sequenceDiagram, erDiagram) for technical documentation.",
        ["Model application architectures using flowchart TD or flowchart LR.", "Generate sequence diagrams showing client-server-database auth and data flows.", "Construct Entity-Relationship diagrams (erDiagram) representing relational schemas.", "Render diagrams cleanly within Markdown code fences with dark theme styling."],
        ["Quote node labels containing parentheses or special characters to prevent syntax errors.", "Keep diagram depth balanced for immediate scannability."])
    add("audio-visualizer-canvas", "Web Audio API Frequency Visualizer", "Generative UI", "bar-chart",
        "Builds real-time music and voice spectrum visualizers using Web Audio API AudioContext and AnalyserNode.",
        ["Initialize AudioContext and connect audio element to AnalyserNode.", "Configure Fast Fourier Transform (FFT) size (fftSize: 2048) and smoothingTimeConstant.", "Extract frequency byte data in requestAnimationFrame loop.", "Render dynamic frequency bars, circular spectrum rings, or oscilloscope waves on Canvas."],
        ["Resume suspended AudioContext on user gesture to comply with browser autoplay policies.", "Normalize decibel ranges for visually balanced waveform movement."])

    # Additional Creative & UX Skills (7 to complete 45)
    add("microcopy-ux-writing", "UX Writing & Conversion Microcopy", "UI/UX Systems", "edit-3",
        "Crafts empathetic, concise UX microcopy for CTAs, validation errors, tooltips, and empty states.",
        ["Audit interface copy for clarity, tone, and cognitive load.", "Formulate positive-action button labels ('Save Changes' instead of 'Submit').", "Write supportive error recovery text explaining next steps.", "Draft informative contextual tooltips for technical settings."],
        ["Keep microcopy conversational yet concise.", "Avoid jargon or technical error codes in user-facing dialogue."])
    add("design-system-storybook", "Storybook Component Documentation", "UI/UX Systems", "book-open",
        "Generates automated Storybook documentation with controls, viewports, and accessibility checks.",
        ["Draft .stories.tsx files with default, active, disabled, and loading component variants.", "Configure Storybook ArgTypes for live interactive prop tweaking.", "Enable Storybook a11y addon for automated accessibility violation reporting.", "Set responsive viewport presets for mobile, tablet, and desktop."],
        ["Document edge cases (very long text, missing avatars) in story permutations.", "Export static Storybook build for team design reviews."])
    add("typography-hierarchies", "Font Pairing & Typographic Rhythm", "UI/UX Systems", "type",
        "Harmonizes heading and body font pairings, vertical rhythm, and optical baseline alignments.",
        ["Pair expressive display serif or sans-serif heading fonts with high-legibility body fonts.", "Establish 4px or 8px baseline vertical rhythm grid.", "Tune letter-spacing (tighter on large headings, looser on small caps/monospaced labels).", "Configure font-feature-settings for tabular figures and stylistic alternates."],
        ["Avoid loading more than 3 font families to preserve page load speed.", "Specify robust system fallback font stacks."])
    add("color-blindness-simulator", "Color Blindness Accessibility Simulator", "UI/UX Systems", "eye-off",
        "Applies SVG color matrix filters to simulate Deuteranopia, Protanopia, and Tritanopia vision in browser.",
        ["Embed SVG feColorMatrix filters with standard Brettel/Viénot simulation matrices.", "Toggle simulation filter overlays across viewport for design review.", "Identify UI elements that lose critical state contrast when desaturated.", "Add secondary shape or text indicators to elements failing color-only checks."],
        ["Never rely solely on green/red pairs for success/danger indicators.", "Test chart palettes with monochrome/grayscale filters."])
    add("infinite-canvas-whiteboard", "Infinite Zoomable Whiteboard Canvas", "Generative UI", "move",
        "Engineers an infinite zoomable, pannable 2D whiteboard canvas with spatial indexing and minimap.",
        ["Implement pan and pinch-to-zoom matrix transformations using CSS transform or Canvas.", "Convert screen coordinates to virtual canvas world coordinates.", "Implement spatial viewport culling to render only objects currently in view.", "Add an interactive mini-map preview in the corner showing global canvas bounds."],
        ["Debounce coordinate updates during rapid panning.", "Use requestAnimationFrame for smooth 60fps pan/zoom."])
    add("card-stack-carousel", "3D Gesture Card Stack Carousel", "Motion & Animation", "layers",
        "Builds an interactive 3D swipeable card stack with touch dragging, rotation physics, and depth cues.",
        ["Calculate perspective 3D depth, scale, and z-index offsets across card stack layers.", "Implement pointer drag tracking with spring inertia and velocity release.", "Animate card dismissal with rotation tilt and fade-out.", "Bring next card into primary focus with smooth spring interpolation."],
        ["Support keyboard left/right arrow navigation for accessibility.", "Clamp drag resistance to give cards realistic tactile weight."])
    add("responsive-bento-dashboard", "Executive Bento Analytics Dashboard", "Modern Layouts", "layout",
        "Designs an executive KPI analytics dashboard with bento grid metrics, live sparklines, and status badges.",
        ["Assemble top-tier KPI summary tiles with sparkline trends and percentage deltas.", "Integrate multi-series area charts for revenue and user growth trajectories.", "Add quick-action utility cards and real-time activity feed ticker.", "Ensure seamless 1-column mobile collapse and ultra-wide monitor scaling."],
        ["Use subtle luminous color accents for positive indicators.", "Keep critical top-line metrics visible without scrolling."])

    return skills
