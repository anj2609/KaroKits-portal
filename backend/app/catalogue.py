"""The starting asset type catalogue and industry list. Migration 0007 copies them into the asset_kinds and
industry_fits tables, where they are edited in the dashboard; adding a type or an industry is one new row.

An ASSET TYPE is one kind of picture a game slot can need: a balloon, a lantern, a drink bottle, a banner. Its rules
(size, shape, background) are what a brand's picture must follow, so the picture goes into the slot exactly.
  shape: "round"   a circle on a transparent background (balloon, ball, coin)
         "outline" the object's own outline on a transparent background (lantern, bottle, sneaker, candy)
         "rect"    an opaque rectangle (banner, poster, sign plate)
  role:  play_piece | reward | power_up | equipment | prop | surface (what it does in a game)
  universal: every brand can supply it, whatever its industry: surfaces carry a logo, and brandable play pieces carry a
             brand's colours and logo (a balloon, a lantern, a block). Products (a can, a sneaker) only suit some industries.
  category: the matching node of Google's product taxonomy (google.com/basepages/producttype/taxonomy.en-US.txt, about
            5,600 categories), so any real product has a home; types that are not products (a lantern piece) have none.
  max_variants: how many different pictures a brand can upload (4 lantern colours, 8 bricks); slots name the variant.
"""

P, BIG, WIDE, TALL, BAR = (256, 256), (512, 512), (1024, 256), (768, 512), (512, 128)

#        key              name                  size  shape      role          universal category                                                              variants  hint
_KINDS = [
    # --- surfaces: every brand ---
    ("banner",          "Banner",              WIDE, "rect",    "surface",    True,  None, 1, "A wide strip: logo and a line or picture. No words the game shows on top (e.g. 'New best!')."),
    ("poster",          "Poster",              TALL, "rect",    "surface",    True,  None, 1, "A wall poster or billboard in the game world, 3:2 landscape."),
    ("sign_plate",      "Sign plate",          BAR,  "rect",    "surface",    True,  None, 1, "A small 4:1 plate (on a hoop, a door, a shelf): logo on brand colour."),
    ("floor_logo",      "Floor logo",          WIDE, "outline", "surface",    True,  None, 1, "A logo painted on the floor or a court: the logo only, transparent around it."),
    # --- brandable play pieces and rewards: every brand ---
    ("balloon",         "Balloon",             P,    "round",   "play_piece", True,  "Arts & Entertainment > Party & Celebration > Party Supplies > Balloons", 4,
     "A round balloon in brand colours with the logo printed on it. Keep the shine; no string (the game draws it)."),
    ("lantern",         "Lantern",             P,    "outline", "play_piece", True,  "Home & Garden > Decor > Seasonal & Holiday Decorations", 4,
     "A paper lantern, the same outline as the game's, in brand colours with the logo on the paper. One per colour."),
    ("block",           "Tower block",         BAR,  "rect",    "play_piece", True,  None, 4, "A stackable 4:1 block or crate: brand colour, logo or pattern on the side."),
    ("brick",           "Brick",               (384, 128), "rect", "play_piece", True, None, 8, "A 3:1 brick: brand colour and logo. One per colour the game uses."),
    ("paddle",          "Paddle / platform",   BAR,  "outline", "play_piece", True,  None, 5, "A paddle or platform skin, 4:1, rounded ends, logo in the middle."),
    ("coin",            "Coin",                P,    "round",   "reward",     True,  None, 1, "A round coin or token with the brand's mark embossed."),
    ("star",            "Star",                P,    "outline", "reward",     True,  None, 1, "A five-point star in brand colours, logo in the centre."),
    ("gem",             "Gem",                 P,    "outline", "reward",     True,  "Apparel & Accessories > Jewelry > Loose Stones", 4, "A cut gem in brand colours."),
    ("crown",           "Crown",               P,    "outline", "reward",     True,  None, 1, "A crown or trophy reward in brand colours."),
    ("mascot",          "Mascot / character",  P,    "outline", "play_piece", True,  None, 1, "The brand's mascot or a character in its colours, facing right, whole body."),
    ("app_icon",        "App icon",            P,    "outline", "prop",       False, "Software > Computer Software", 1, "The brand's app icon: rounded square, transparent corners."),
    # --- drinks ---
    ("drink_can",       "Drink can",           P,    "outline", "prop",       False, "Food, Beverages & Tobacco > Beverages > Soda", 4, "An upright can, front label facing out, centred."),
    ("drink_bottle",    "Drink bottle",        P,    "outline", "power_up",   False, "Food, Beverages & Tobacco > Beverages", 4,
     "An upright bottle (sports drink, water, soda), label facing out. The game draws any glow or aura around it."),
    ("cup",             "Cup / mug",           P,    "outline", "prop",       False, "Food, Beverages & Tobacco > Beverages > Coffee", 2, "A takeaway cup or mug with the logo, upright, centred."),
    ("juice_box",       "Juice box / carton",  P,    "outline", "prop",       False, "Food, Beverages & Tobacco > Beverages > Juice", 2, "A carton or juice box, front facing out."),
    # --- food ---
    ("fruit",           "Fruit",               P,    "outline", "play_piece", False, "Food, Beverages & Tobacco > Food Items > Fruits & Vegetables > Fresh & Frozen Fruits", 6,
     "One whole fruit, the same kind as the game's (apple, banana, grapes, orange), with the brand's sticker or colours."),
    ("candy",           "Candy / sweet",       P,    "outline", "play_piece", False, "Food, Beverages & Tobacco > Food Items > Candy & Chocolate", 4, "One wrapped sweet or candy piece."),
    ("chocolate_bar",   "Chocolate bar",       P,    "outline", "prop",       False, "Food, Beverages & Tobacco > Food Items > Candy & Chocolate", 2, "A bar in its wrapper, tilted slightly."),
    ("snack_bag",       "Snack bag",           P,    "outline", "prop",       False, "Food, Beverages & Tobacco > Food Items > Snack Foods > Chips", 2, "A chips or snack bag, front facing out."),
    ("cookie",          "Cookie / biscuit",    P,    "round",   "prop",       False, "Food, Beverages & Tobacco > Food Items > Bakery > Cookies", 2, "One cookie or biscuit, top view."),
    ("burger",          "Burger",              P,    "outline", "prop",       False, "Food, Beverages & Tobacco > Food Items > Prepared Foods", 2, "A burger, side view."),
    ("pizza",           "Pizza slice",         P,    "outline", "prop",       False, "Food, Beverages & Tobacco > Food Items > Prepared Foods", 2, "One slice, tip down."),
    ("fries",           "Fries",               P,    "outline", "prop",       False, "Food, Beverages & Tobacco > Food Items > Prepared Foods", 1, "Fries in the brand's box."),
    ("ice_cream",       "Ice cream",           P,    "outline", "prop",       False, "Food, Beverages & Tobacco > Food Items > Frozen Desserts & Novelties > Ice Cream & Frozen Yogurt", 2, "A cone, cup or stick, upright."),
    ("cereal_box",      "Food box / pack",     P,    "outline", "prop",       False, "Food, Beverages & Tobacco > Food Items > Grains, Rice & Cereal > Cereal & Granola", 2, "A box or pack, front facing out."),
    ("popcorn",         "Popcorn",             P,    "outline", "prop",       False, "Food, Beverages & Tobacco > Food Items > Snack Foods > Popcorn", 1, "A popcorn bucket with the logo."),
    # --- sport and fashion ---
    ("ball",            "Ball",                P,    "round",   "play_piece", False, "Sporting Goods > Athletics", 3,
     "A real ball of the game's sport (basketball, football, tennis), with the brand's logo and panels. It must look like a ball."),
    ("sneaker",         "Sneaker",             P,    "outline", "prop",       False, "Apparel & Accessories > Shoes", 2, "One shoe, side view, toe right."),
    ("t_shirt",         "T-shirt / jersey",    P,    "outline", "prop",       False, "Apparel & Accessories > Clothing > Shirts & Tops", 2, "A shirt or jersey laid flat, logo on the chest."),
    ("cap",             "Cap / hat",           P,    "outline", "prop",       False, "Apparel & Accessories > Clothing Accessories > Hats", 1, "A cap, three-quarter view."),
    ("racket",          "Racket / bat",        P,    "outline", "prop",       False, "Sporting Goods > Athletics > Racquetball & Squash", 1, "A racket or bat, diagonal."),
    ("skateboard",      "Skateboard",          P,    "outline", "prop",       False, "Sporting Goods > Outdoor Recreation > Skateboarding > Skateboards", 1, "A board, deck art facing out."),
    ("sports_bag",      "Sports bag",          P,    "outline", "prop",       False, "Luggage & Bags > Duffel Bags", 1, "A duffel or gym bag."),
    ("handbag",         "Handbag",             P,    "outline", "prop",       False, "Apparel & Accessories > Handbags, Wallets & Cases > Handbags", 4, "A handbag, front view, handles up."),
    ("wallet",          "Wallet",              P,    "outline", "prop",       False, "Apparel & Accessories > Handbags, Wallets & Cases > Wallets & Money Clips", 1, "A wallet, front view."),
    ("sunglasses",      "Sunglasses",          P,    "outline", "prop",       False, "Apparel & Accessories > Clothing Accessories > Sunglasses", 1, "A pair of sunglasses, front view."),
    ("watch",           "Watch",               P,    "outline", "prop",       False, "Apparel & Accessories > Jewelry > Watches", 1, "A wristwatch, face forward."),
    ("perfume",         "Perfume bottle",      P,    "outline", "prop",       False, "Health & Beauty > Personal Care > Cosmetics > Perfume & Cologne", 1, "A perfume bottle, upright."),
    ("lipstick",        "Lipstick",            P,    "outline", "prop",       False, "Health & Beauty > Personal Care > Cosmetics > Makeup > Lip Makeup > Lipstick", 2, "A lipstick, open, upright."),
    ("cream_jar",       "Cream jar / tube",    P,    "outline", "prop",       False, "Health & Beauty > Personal Care > Cosmetics > Skin Care", 2, "A jar, tube or pump bottle."),
    # --- devices and other products ---
    ("phone",           "Phone",               P,    "outline", "prop",       False, "Electronics > Communications > Telephony > Mobile Phones", 1, "A phone, screen forward, upright."),
    ("headphones",      "Headphones",          P,    "outline", "prop",       False, "Electronics > Audio > Audio Components > Headphones & Headsets", 1, "Headphones or earbuds."),
    ("laptop",          "Laptop / tablet",     P,    "outline", "prop",       False, "Electronics > Computers > Laptops", 1, "Open laptop or tablet, screen forward."),
    ("game_controller", "Game controller",     P,    "outline", "prop",       False, "Electronics > Video Game Consoles", 1, "A controller, top view."),
    ("car",             "Car",                 P,    "outline", "prop",       False, "Vehicles & Parts > Vehicles > Motor Vehicles > Cars, Trucks & Vans", 2, "A car, side view, facing right."),
    ("suitcase",        "Suitcase",            P,    "outline", "prop",       False, "Luggage & Bags > Suitcases", 1, "A suitcase, upright."),
    ("toy",             "Toy",                 P,    "outline", "prop",       False, "Toys & Games > Toys", 2, "One toy, whole, facing forward."),
    ("book",            "Book",                P,    "outline", "prop",       False, "Media > Books", 1, "A book, cover forward."),
    ("payment_card",    "Payment card",        P,    "outline", "prop",       False, None, 1, "A card, slightly tilted, inside the square frame."),
    ("shopping_bag",    "Shopping bag",        P,    "outline", "prop",       False, "Luggage & Bags > Shopping Totes", 1, "A paper or tote bag with the logo."),
    ("gift_box",        "Gift box",            P,    "outline", "reward",     False, "Arts & Entertainment > Party & Celebration > Gift Giving > Gift Wrapping", 1, "A wrapped gift box."),
    ("parcel",          "Parcel",              P,    "outline", "prop",       False, None, 1, "A delivery box with the logo tape."),
    ("pet_food",        "Pet food pack",       P,    "outline", "prop",       False, "Animals & Pet Supplies > Pet Supplies > Dog Supplies > Dog Food", 1, "A bag or can of pet food."),
    ("ticket",          "Ticket",              P,    "outline", "prop",       False, None, 1, "A ticket stub, tilted."),
]

KINDS = [dict(key=k, name=n, width=s[0], height=s[1], shape=sh, role=r, universal=u, category=c, max_variants=v, hint=h)
         for k, n, s, sh, r, u, c, v, h in _KINDS]
KIND_KEYS = [k["key"] for k in KINDS]
SURFACES = ["banner", "poster", "sign_plate", "floor_logo"]

# Industries, after the IAB Ad Product Taxonomy 2.0 (the ad industry's standard list of what is advertised). Each says
# which product asset types it can supply; universal types (surfaces, brandable play pieces) come on top for everyone.
# themes: the game themes it suits best (to sort games in the preview). sensitive: never placed until someone edits it.
#              key                      name                               asset types                                                       themes
_INDUSTRIES = [
    ("soft_drinks",            "Soft drinks & juices",             ["drink_can", "drink_bottle", "cup", "juice_box"],              ["cafe", "party", "food", "sports", "summer"]),
    ("energy_sports_drinks",   "Energy & sports drinks",           ["drink_can", "drink_bottle"],                                  ["sports", "street", "fitness", "city"]),
    ("water",                  "Bottled water",                    ["drink_bottle"],                                               ["sports", "fitness", "summer"]),
    ("coffee_tea",             "Coffee & tea",                     ["cup", "drink_bottle", "drink_can"],                           ["cafe", "city", "focus"]),
    ("snacks_confectionery",   "Snacks & confectionery",           ["candy", "chocolate_bar", "snack_bag", "cookie", "popcorn"],   ["party", "food", "arcade", "puzzle"]),
    ("grocery_food",           "Grocery & packaged food",          ["fruit", "cereal_box", "snack_bag", "juice_box", "cookie"],    ["food", "cafe", "puzzle"]),
    ("fresh_produce",          "Fresh produce",                    ["fruit"],                                                      ["food", "puzzle"]),
    ("dairy_ice_cream",        "Dairy & ice cream",                ["ice_cream", "juice_box", "cup"],                              ["summer", "food", "party"]),
    ("restaurants_fast_food",  "Restaurants & fast food",          ["burger", "pizza", "fries", "ice_cream", "cup", "drink_can"],  ["food", "cafe", "party", "city"]),
    ("food_delivery",          "Food & grocery delivery",          ["parcel", "burger", "pizza", "app_icon"],                      ["food", "city"]),
    ("sportswear",             "Sportswear & footwear",            ["sneaker", "ball", "t_shirt", "cap", "sports_bag"],            ["sports", "street", "fitness"]),
    ("sports_equipment",       "Sports equipment",                 ["ball", "racket", "skateboard", "sports_bag"],                 ["sports", "street", "fitness"]),
    ("sports_leagues",         "Sports leagues & teams",           ["ball", "t_shirt", "cap", "ticket"],                           ["sports", "street"]),
    ("apparel",                "Apparel & accessories",            ["t_shirt", "cap", "sneaker", "handbag", "sunglasses"],         ["street", "city", "party"]),
    ("luxury_fashion",         "Luxury fashion",                   ["handbag", "wallet", "sunglasses", "watch", "perfume", "sneaker"], ["city", "party", "festival"]),
    ("jewelry_watches",        "Jewellery & watches",              ["watch", "gem"],                                               ["city", "festival"]),
    ("beauty_cosmetics",       "Beauty & cosmetics",               ["lipstick", "perfume", "cream_jar"],                           ["party", "city", "festival"]),
    ("personal_care",          "Personal care & health",           ["cream_jar", "drink_bottle"],                                  ["fitness", "focus"]),
    ("pharma",                 "Pharmacy & medicine",              ["cream_jar"],                                                  []),
    ("consumer_electronics",   "Consumer electronics",             ["phone", "headphones", "laptop", "game_controller"],           ["tech", "arcade", "space", "city"]),
    ("telecom",                "Telecom & mobile networks",        ["phone", "app_icon"],                                          ["tech", "city", "arcade"]),
    ("video_games",            "Video games & consoles",           ["game_controller", "app_icon", "mascot"],                      ["arcade", "tech", "space"]),
    ("software_apps",          "Software & apps",                  ["app_icon", "phone", "laptop"],                                ["tech", "focus", "city"]),
    ("music_streaming",        "Music & streaming",                ["headphones", "app_icon"],                                     ["party", "festival", "city"]),
    ("entertainment",          "Movies, TV & entertainment",       ["popcorn", "ticket", "mascot"],                                ["party", "festival", "arcade"]),
    ("toys",                   "Toys & games",                     ["toy", "ball", "game_controller"],                             ["arcade", "party", "puzzle"]),
    ("automotive",             "Cars & automotive",                ["car"],                                                        ["city", "street", "sports"]),
    ("travel",                 "Travel, airlines & hotels",        ["suitcase", "ticket"],                                         ["festival", "summer", "city"]),
    ("retail_ecommerce",       "Retail & e-commerce",              ["shopping_bag", "gift_box", "parcel", "app_icon"],             ["city", "party"]),
    ("home_furniture",         "Home & furniture",                 ["gift_box", "cup"],                                            ["cafe", "focus"]),
    ("pets",                   "Pets & pet food",                  ["pet_food", "toy", "ball"],                                    ["party", "puzzle"]),
    ("finance_banking",        "Banking & payments",               ["payment_card", "coin", "app_icon"],                           []),
    ("insurance",              "Insurance",                        [],                                                             []),
    ("education",              "Education & books",                ["book", "app_icon"],                                           ["focus", "puzzle"]),
    ("real_estate",            "Real estate",                      [],                                                             ["city"]),
    ("government_nonprofit",   "Government & non-profit",          [],                                                             []),
    ("other",                  "Other",                            [],                                                             []),
    # sensitive: nothing is placed until someone edits the industry (age-gated games only)
    ("alcohol",                "Alcohol",                          [],                                                             []),
    ("gambling",               "Gambling & betting",               [],                                                             []),
]
SENSITIVE = {"alcohol", "gambling"}
INDUSTRIES = [dict(key=k, name=n, asset_kinds=a, themes=t, sensitive=k in SENSITIVE) for k, n, a, t in _INDUSTRIES]
