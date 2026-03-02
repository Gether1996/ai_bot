"""
1000+ najpopulárnejších Instagram hashtagov
Použitie ako fallback keď AI zlyhá alebo je rate-limited
"""

POPULAR_HASHTAGS = [
    # General & Lifestyle (300+)
    "#love", "#instagood", "#photooftheday", "#beautiful", "#happy",
    "#cute", "#picoftheday", "#follow", "#followme", "#like4like",
    "#instadaily", "#instalike", "#instamood", "#igers", "#girl",
    "#tweegram", "#amazing", "#smile", "#look", "#instalove",
    "#likeforlike", "#instacool", "#instago", "#colorful", "#style",
    "#swag", "#fun", "#instagramhub", "#cool", "#girls",
    "#family", "#nofilter", "#life", "#pretty", "#repost",
    "#hair", "#my", "#sun", "#webstagram", "#iphoneonly",
    "#sky", "#iphonesia", "#photo", "#followback", "#tflers",
    "#beach", "#christmas", "#red", "#bestoftheday", "#pink",
    "#black", "#party", "#blue", "#makeup", "#eyes",
    "#work", "#motivation", "#goals", "#lifestyle", "#inspiration",
    "#friends", "#selfie", "#me", "#instapic", "#instacool",
    "#instago", "#all_shots", "#follow4follow", "#textgram", "#instafollow",
    "#ig_daily", "#igaddict", "#instatalent", "#photooftheday", "#instagood",
    "#bestoftheday", "#instadaily", "#igdaily", "#webstagram", "#instamood",
    "#tweegram", "#picoftheday", "#igers", "#girl", "#beautiful",
    "#instacool", "#colorful", "#style", "#swag", "#instagramhub",
    "#sunset", "#sunrise", "#morning", "#night", "#lights",
    "#goodmorning", "#goodnight", "#weekend", "#weekendvibes", "#friday",
    "#saturday", "#sunday", "#today", "#instaday", "#dailyphoto",
    "#instapic", "#instagood", "#instagram", "#ig", "#like",
    "#follow", "#followme", "#tagsforlikes", "#likeforfollow", "#l4l",
    "#instafollow", "#followback", "#instalike", "#instamood", "#tweegram",
    "#instasize", "#instacool", "#instadaily", "#igers", "#picoftheday",
    "#girl", "#summer", "#fun", "#smile", "#friends",
    "#hair", "#swag", "#igers", "#portrait", "#instafamous",
    "#cool", "#instago", "#follow4follow", "#colorful", "#style",
    "#life", "#amazing", "#beauty", "#model", "#pretty",
    "#vsco", "#vscocam", "#vscogood", "#vscodaily", "#vscofilm",
    "#lfl", "#fff", "#l4l", "#f4f", "#likeforfollow",
    "#likesforlikes", "#followforfollow", "#follow4followback", "#like4likes", "#likes4likes",
    "#instafashion", "#instastyle", "#instapic", "#instagirl", "#instaboy",
    "#lifestyle", "#lifestyleblogger", "#life", "#lives", "#livestyle",
    "#daily", "#dailylife", "#everyday", "#everydaylife", "#routine",
    "#morning", "#morningroutine", "#night", "#nightroutine", "#mood",
    "#vibes", "#energy", "#feelings", "#emotions", "#thoughts",
    "#mindset", "#positivevibes", "#positivity", "#positive", "#happiness",
    "#joy", "#smile", "#laugh", "#fun", "#enjoying",
    "#moment", "#moments", "#memories", "#memory", "#nostalgia",
    "#throwback", "#tbt", "#throwbackthursday", "#fbf", "#flashbackfriday",
    "#goodtimes", "#goodvibes", "#blessed", "#grateful", "#thankful",
    "#love", "#loveit", "#lovethis", "#loving", "#lovestory",
    "#couple", "#couplegoals", "#relationship", "#together", "#romance",
    "#date", "#datenight", "#boyfriend", "#girlfriend", "#bae",
    "#instalove", "#instacouple", "#lovers", "#hugs", "#kisses",
    "#family", "#familytime", "#familyfirst", "#familylove", "#fam",
    "#mom", "#dad", "#parents", "#kids", "#children",
    "#baby", "#babies", "#cute", "#adorable", "#sweet",
    "#home", "#house", "#apartment", "#room", "#bedroom",
    "#livingroom", "#kitchen", "#interiordesign", "#interior", "#decor",
    "#homedecor", "#homedesign", "#homesweethome", "#cozy", "#cozyathome",
    "#relax", "#relaxing", "#chill", "#chilling", "#rest",
    "#selfcare", "#metime", "#selflove", "#confidence", "#beauty",
    "#beautiful", "#gorgeous", "#pretty", "#cute", "#hot",
    "#sexy", "#fashion", "#style", "#outfit", "#ootd",
    "#look", "#lookoftheday", "#outfitoftheday", "#todaysoutfit", "#whatiwore",
    "#fashion", "#fashionable", "#fashionstyle", "#styleinspo", "#stylish",
    "#trend", "#trendy", "#trends", "#trending", "#viral",
    "#explore", "#explorepage", "#explorer", "#discover", "#new",
    "#latest", "#update", "#news", "#now", "#current",
    "#instagram", "#insta", "#ig", "#instagood", "#instadaily",
    "#shopping", "#shop", "#store", "#buy", "#online",
    "#sale", "#deals", "#offer", "#discount", "#promo",
    "#weekend", "#weekendvibes", "#weekendmood", "#saturday", "#sunday",
    "#friday", "#tgif", "#happyweekend", "#weekendtime", "#weekendfun",
    "#party", "#partytime", "#partynight", "#nightout", "#nightlife",
    "#club", "#bar", "#drinks", "#fun", "#dancing",
    "#music", "#song", "#concert", "#live", "#artist",
    "#photography", "#photo", "#photographer", "#photooftheday", "#picoftheday",
    "#camera", "#canon", "#nikon", "#sony", "#fujifilm",
    "#art", "#artist", "#creative", "#design", "#designer",
    "#color", "#colors", "#colorful", "#blackandwhite", "#bnw",
    "#nature", "#naturephotography", "#landscape", "#outdoor", "#sky",
    "#sunset", "#sunrise", "#clouds", "#sun", "#moon",
    "#travel", "#travelphotography", "#traveling", "#trip", "#vacation",
    "#adventure", "#explore", "#wanderlust", "#world", "#journey",
    
    # Fashion & Beauty (150)
    "#fashion", "#style", "#stylish", "#model", "#fashionista",
    "#shopping", "#glam", "#outfit", "#ootd", "#wear",
    "#beauty", "#beautiful", "#makeup", "#hair", "#hairstyle",
    "#instafashion", "#shoes", "#fashionblogger", "#dress", "#styles",
    "#jewelry", "#nails", "#accessories", "#vintage", "#designer",
    "#lookbook", "#instastyle", "#fashiongram", "#fashionable", "#outfitoftheday",
    "#streetstyle", "#casualstyle", "#fashionlover", "#fashionpost", "#fashiondesign",
    "#mensfashion", "#womensfashion", "#mensweardaily", "#mensstyle", "#womenstyle",
    "#nailart", "#naildesign", "#nailsofinstagram", "#nailpolish", "#manicure",
    "#makeupaddict", "#makeuplover", "#makeupjunkie", "#beautyblogger", "#skincare",
    "#instamakeup", "#makeuptutorial", "#makeupartist", "#makeupoftheday", "#beautygram",
    "#haircut", "#haircolor", "#hairdo", "#hairstyles", "#hairoftheday",
    "#fashionblog", "#styleinspo", "#styleblogger", "#ootdshare", "#outfitinspo",
    "#streetwear", "#urbanstyle", "#casuallook", "#dailylook", "#fashiondiaries",
    "#accessories", "#bag", "#handbag", "#purse", "#watch",
    "#sunglasses", "#hat", "#scarf", "#belt", "#bracelet",
    "#ring", "#earrings", "#necklace", "#jewelry", "#jewellery",
    "#sneakers", "#heels", "#boots", "#sandals", "#footwear",
    "#denim", "#jeans", "#jacket", "#coat", "#sweater",
    "#tshirt", "#shirt", "#pants", "#shorts", "#skirt",
    "#skincareroutine", "#beautytips", "#beautycare", "#glowingskin", "#clearskin",
    "#naturalmakeup", "#makeuplife", "#makeupobsessed", "#lipstick", "#mascara",
    "#eyeliner", "#eyeshadow", "#foundation", "#concealer", "#blush",
    "#hairstylist", "#hairgoals", "#hairinspo", "#hairtransformation", "#beforeandafter",
    "#fashionweek", "#runway", "#fashionshow", "#hautecouture", "#luxury",
    
    # Food & Drink (100)
    "#food", "#foodporn", "#yummy", "#instafood", "#foodie",
    "#delicious", "#eat", "#dinner", "#homemade", "#yum",
    "#lunch", "#fresh", "#tasty", "#breakfast", "#foodgasm",
    "#cooking", "#foodpics", "#hungry", "#foodblogger", "#recipe",
    "#foodlover", "#dessert", "#foodstagram", "#healthyfood", "#restaurant",
    "#foodphotography", "#foodies", "#chef", "#eating", "#foodart",
    "#drinks", "#drink", "#cocktails", "#beer", "#wine",
    "#coffee", "#tea", "#latte", "#coffeetime", "#coffeelover",
    "#baking", "#cake", "#chocolate", "#sweet", "#sweets",
    "#healthyeating", "#vegan", "#vegetarian", "#organic", "#cleaneating",
    "#pizza", "#burger", "#sushi", "#pasta", "#salad",
    "#breakfast", "#brunch", "#lunch", "#dinner", "#snack",
    "#homecooking", "#foodprep", "#mealprep", "#instafood", "#foodoftheday",
    "#yummyfood", "#foodlovers", "#eatingout", "#restaurant", "#cafe",
    "#bakery", "#desserts", "#sweettooth", "#icecream", "#cookies",
    "#healthylife", "#eatwell", "#nutrition", "#balanced", "#wellness",
    "#coffeeaddict", "#coffeeholic", "#coffeeshop", "#espresso", "#cappuccino",
    "#smoothie", "#juice", "#healthy", "#fitness", "#protein",
    
    # Travel & Nature (150)
    "#travel", "#trip", "#vacation", "#traveling", "#travelphotography",
    "#instatravel", "#adventure", "#travelgram", "#explore", "#wanderlust",
    "#tourism", "#landscape", "#nature", "#beautifuldestinations", "#traveltheworld",
    "#traveler", "#travelling", "#traveladdict", "#travelblogger", "#traveldiaries",
    "#mountains", "#hiking", "#camping", "#outdoor", "#trekking",
    "#beach", "#beachlife", "#ocean", "#sea", "#waves",
    "#sunset", "#sunrise", "#sand", "#tropical", "#island",
    "#summer", "#summertime", "#summervibes", "#holiday", "#holidays",
    "#paradise", "#vacation", "#vacationmode", "#getaway", "#relaxation",
    "#city", "#citylife", "#urban", "#architecture", "#skyline",
    "#europe", "#asia", "#america", "#usa", "#world",
    "#nature", "#naturephotography", "#wildlife", "#forest", "#tree",
    "#flowers", "#flower", "#garden", "#spring", "#plants",
    "#animal", "#animals", "#pet", "#pets", "#dog",
    "#dogs", "#dogsofinstagram", "#puppy", "#cat", "#cats",
    "#catsofinstagram", "#kitten", "#bird", "#birds", "#horse",
    "#sky", "#clouds", "#sun", "#moon", "#stars",
    "#autumn", "#fall", "#winter", "#snow", "#summer",
    "#park", "#countryside", "#outdoor", "#naturelover", "#earthpix",
    "#roadtrip", "#journey", "#trip", "#explore", "#adventure",
    
    # Fitness & Motivation (100)
    "#fitness", "#gym", "#workout", "#fit", "#motivation",
    "#health", "#training", "#healthy", "#fitnessmotivation", "#gymlife",
    "#strong", "#cardio", "#exercise", "#sport", "#active",
    "#yoga", "#running", "#run", "#runner", "#cycling",
    "#wellness", "#selfcare", "#mindfulness", "#meditation", "#balance",
    "#goals", "#success", "#inspire", "#grind", "#hustle",
    "#determination", "#dedication", "#progress", "#improvement", "#growth",
    "#healthylifestyle", "#fitlife", "#getfit", "#stayfit", "#workhard",
    "#nevergiveup", "#believeinyourself", "#youcandoit", "#keepgoing", "#stayfocused",
    "#positivity", "#positivevibes", "#goodvibes", "#energy", "#power",
    "#strength", "#courage", "#confidence", "#mindset", "#attitude",
    "#quotes", "#quote", "#motivation", "#inspiration", "#motivationalquotes",
    "#inspirationalquotes", "#quotesoftheday", "#wisdom", "#words", "#truth",
    "#dream", "#dreams", "#goals", "#ambition", "#vision",
    "#blessed", "#grateful", "#thankful", "#happiness", "#joy",
]


def get_random_hashtags(count=10):
    """
    Vráti náhodných X hashtagov zo zoznamu
    
    Args:
        count: Počet hashtagov (default 10)
    
    Returns:
        str: Caption s hashtagami oddelenými medzerami
    """
    import random
    selected = random.sample(POPULAR_HASHTAGS, min(count, len(POPULAR_HASHTAGS)))
    return " ".join(selected)


def get_hashtags_by_category(category="general", count=10):
    """
    Vráti náhodné hashtagy podľa kategórie
    
    Args:
        category: "general", "fashion", "food", "travel", "fitness"
        count: Počet hashtagov
    
    Returns:
        str: Caption s hashtagami
    """
    import random
    
    # Definícia rozsahov pre kategórie (pozície v liste)
    categories = {
        "general": (0, 300),
        "fashion": (300, 450),
        "food": (450, 550),
        "travel": (550, 700),
        "fitness": (700, 800)
    }
    
    if category in categories:
        start, end = categories[category]
        category_hashtags = POPULAR_HASHTAGS[start:end]
        selected = random.sample(category_hashtags, min(count, len(category_hashtags)))
        return " ".join(selected)
    else:
        # Fallback na random z celého listu
        return get_random_hashtags(count)
