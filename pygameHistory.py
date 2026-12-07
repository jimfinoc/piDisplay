import pygame
import datetime
import time
import random
import math
# from threading import Thread, Event
from multiprocessing import Process, Value, Manager, Lock
from ctypes import c_char_p
import json
# from stockDataFunctions import return_details
# from stockDataFunctions import return_positions
# from stockDataFunctions import return_orders
from stockDataFunctions import RedisConnection
myRedis = RedisConnection()
myRedis.connect()

import copy
import argparse
import os
from dotenv import load_dotenv

load_dotenv(".env")
last_three = os.getenv("last_three")


SerialModuleEnabled = False
UDPacketModuleEnabled = False
UDP_ip = "127.0.0.1"  # Example: localhost
UDP_port = 12345     # Example port


time_between_redis_pulls = 1
time_to_show_text = 2

textPortfolioSetTime = time.time()
textSortSetTime = time.time()
textAutoCheckTime = time.time()
textStockSetTime = time.time()

parser = argparse.ArgumentParser()
parser.add_argument("-s", "--sort", choices=['Name','Percent'], default=['Name'], help="Sort stocks by Name")
parser.add_argument("-p", "--portfolio", choices=['All','Stocks','Options','Both','Speculation','Others'], default=['Options'], help="Who's portfolio to show")
parser.add_argument("-e", "--equity", type=str, default="", help="This should be a stock (equity) symbol, if an equity is entered, the auto function will be overridden 'No'")
parser.add_argument("-a", "--auto", choices=['Yes','No','Sync'], default=["Sync"], help="automatically select the next stock after a few seconds of inactivity")
parser.add_argument("-r", "--refresh", type=float, default=10, help="time in seconds to advance to the next stock")
args = parser.parse_args()

# Normalize CLI arguments to lists so internal handling is consistent
if isinstance(args.sort, str):
    args.sort = [args.sort]
if isinstance(args.portfolio, str):
    args.portfolio = [args.portfolio]
if isinstance(args.auto, str):
    args.auto = [args.auto]

if args.equity:
    args.equity = [args.equity.upper()]
    args.auto = ['No']
else:
    args.equity = []

if not os.path.isfile(".env"): 
    print("No .env file found, please create one with your API keys")
    quit()

def prRed(skk): print("\033[91m {}\033[00m" .format(skk))
def prGreen(skk): print("\033[92m {}\033[00m" .format(skk))
def prYellow(skk): print("\033[93m {}\033[00m" .format(skk))
def prLightPurple(skk): print("\033[94m {}\033[00m" .format(skk))
def prPurple(skk): print("\033[95m {}\033[00m" .format(skk))
def prCyan(skk): print("\033[96m {}\033[00m" .format(skk))
def prBlue(skk): print("\033[94m {}\033[00m" .format(skk))
def prBlack(skk): print("\033[98m {}\033[00m" .format(skk))

def redisPullDataFunction(lock, shared_dict, stop_threads):
    pullcount = 0
    local_stop = False
    start = time.time()
    while not local_stop:
        if time.time() - start > time_between_redis_pulls:
            with lock:
                local_stop = stop_threads.value
                start = time.time()
                temp = myRedis.return_details("My:quotes")
                if temp is not None:
                    shared_dict.clear()
                    shared_dict.update(temp)
    prRed('Stop printing')

if __name__ == '__main__':
    print('args.sort', args.sort)
    print('args.portfolio', args.portfolio)
    print('args.equity', args.equity)
    print('args.auto', args.auto)
    print('args.refresh', args.refresh)
    print()

    try:
        import serial
        print("Serial module enabled.")
        SerialModuleEnabled = True
        ser = serial.Serial('/dev/ttyS0', 9600, timeout=1)

        def receive_data():
            if ser.in_waiting > 0:
                received_bytes = ser.readline() # Read until newline or timeout
                try:
                    decoded_data = received_bytes.decode('utf-8').strip()
                    print(f"Received: {decoded_data}")
                    return decoded_data
                except UnicodeDecodeError:
                    print(f"Received non-UTF-8 data: {received_bytes}")
            return None
    except ImportError:
        print("Serial module not found. Not communicating via serial.")
        try:
            import socket
            print("UDP Socket module enabled.")
            UDPacketModuleEnabled = True

            # Create a UDP socket
            sock = socket.socket(socket.AF_INET,  # Internet
                                socket.SOCK_DGRAM) # UDP

            # Bind the socket to the address and port
            sock.bind((UDP_ip, UDP_port))
            sock.settimeout(0)

            print(f"Listening for UDP packets on {UDP_ip}:{UDP_port}")

        except OSError:
            print("UDP Socket error. Not communicating via UDP.")

        except ImportError:
            print("Socket module not found. Not communicating via UDP.")
        print()

    pygame.init()
    pygame.display.set_caption("Stock History Viewer")

    with Manager() as manager:
        temp_dict = manager.dict()
        lock = manager.Lock()        

        stop_threads = Value('b', False)
        p1 = Process(target=redisPullDataFunction, args=(lock, temp_dict, stop_threads))
        p1.start()

        print()
        size = pygame.display.get_desktop_sizes()
        if size[0] == (3440,1440):
            my_screen_size = 10
            my_screen = "Widescreen Big Monitor"
        elif size[0] == (1920,1080):
            my_screen_size = 11
            my_screen = "Standard  Monitor"
        elif size[0] == (800,480) or size[0] == (480,800):
            my_screen_size = 21
            my_screen = "Pi Touchscreen 1 Monitor"
        elif size[0] == (1280,720) or size[0] == (720,1280):
            my_screen_size = 22
            my_screen = "Pi Touchscreen 2 Monitor"
        else:
            my_screen_size = 0
            my_screen = "an 'I'm not sure' Monitor"

        print("Looks like you are using a", my_screen)
        print("Your screen size is ",size[0])
        time.sleep(2)

        if my_screen_size == 21 or my_screen_size == 22:
            flags = pygame.FULLSCREEN
            screen_width=0
            screen_height=0
            pygame.mouse.set_visible(False)
        else:
            flags = pygame.SHOWN | pygame.RESIZABLE
            screen_width=800
            screen_height=480

        display_surface = pygame.display.set_mode([screen_width, screen_height],flags)

        print(pygame.display.Info())
        surface_x, surface_y = display_surface.get_size()
        print('surface_x')
        print(surface_x)
        print('surface_y')
        print(surface_y)
        white = (255, 255, 255)
        yellow = (255, 255, 0)
        red = (128, 0, 0)
        green = (0, 128, 0)
        blue = (0, 0, 128)
        cyan = (0, 255, 255)
        black = (0, 0, 0)
        color = {}
        color[0]=black
        color[1]=white
        color[2]=red
        color[3]=green
        color[4]=blue
        stock_color = {}
        stock_color[0] = (255*10/10,0,0)
        stock_color[1] = (255*9/10,0,0)
        stock_color[2] = (255*8/10,0,0)
        stock_color[3] = (255*7/10,0,0)
        stock_color[4] = (255*6/10,0,0)
        stock_color[5] = (255*5/10,0,0)
        stock_color[6] = (255*4/10,0,0)
        stock_color[7] = (255*3/10,0,0)
        stock_color[8] = (255*2/10,0,0)
        stock_color[9] = (255*1/10,0,0)

        stock_color[10] = black

        stock_color[11] = (0,255*1/10,0)
        stock_color[12] = (0,255*2/10,0)
        stock_color[13] = (0,255*3/10,0)
        stock_color[14] = (0,255*4/10,0)
        stock_color[15] = (0,255*5/10,0)
        stock_color[16] = (0,255*6/10,0)
        stock_color[17] = (0,255*7/10,0)
        stock_color[18] = (0,255*8/10,0)
        stock_color[19] = (0,255*9/10,0)
        stock_color[20] = (0,255*10/10,0)

        done = False
        clock = pygame.time.Clock()
        moving_x = 0
        moving_y = 0
        test_x = 5 / 800 * surface_x
        test_y = 450 / 480 * surface_y
        displayStock = ""
        highPrice = 0
        lowPrice = 0
        stock_52_week_high = 0
        stock_52_week_low = 0
        currentPrice = 0
        largestDate = 0

        current_year = 0
        last_year = 0
        years = []
        all_option_dates = []

        default_timecheck = int(datetime.datetime.now().timestamp()*1000)
        stock_history = myRedis.return_details("My:stock_history") or {}
        if stock_history:
            random_key = random.choice(list(stock_history.keys()))
            stock_history_candles = stock_history.get(random_key, {}).get('candles', [])
            for each in stock_history_candles:
                if each['datetime'] < default_timecheck:
                    default_timecheck = each['datetime']

        last_received_message = None
        last_stock_change_time = time.time()

        while not done:
            clock.tick(30)
            today = datetime.date.today()
            current_year = today.year
            years = [current_year]
            equities = []
            redisFilterData = {}
            with lock:
                redisAllDataPull = copy.deepcopy(dict(temp_dict))

            if SerialModuleEnabled:
                received_message = receive_data()
                if received_message:
                    last_received_message = received_message.upper()
            if UDPacketModuleEnabled:
                try:
                    data, addr = sock.recvfrom(64)
                    received_message = data.decode('utf-8').strip()
                    print(f"Received UDP packet: {received_message} from {addr}")
                    if received_message:
                        last_received_message = received_message.upper()
                except socket.error:
                    pass

            list_of_symbol_open_orders = []
            My_open_orders = myRedis.return_orders("open")
            for each in My_open_orders:
                for each_leg in each["orderLegCollection"]:
                    if each_leg["orderLegType"] == "OPTION":
                        list_of_symbol_open_orders.append(each_leg["instrument"]["symbol"])

            if 'All' in args.portfolio:
                for each in redisAllDataPull:
                    redisFilterData[each] = redisAllDataPull[each]
                    equities.append(each)
            elif 'Stocks' in args.portfolio:
                for each in myRedis.return_positions("stock"):
                    if each in redisAllDataPull:
                        redisFilterData[each] = redisAllDataPull[each]
                        equities.append(each)
            elif 'Options' in args.portfolio:
                for each in myRedis.return_positions("option"):
                    if each in redisAllDataPull:
                        redisFilterData[each] = redisAllDataPull[each]
                        equities.append(each)
            elif 'Both' in args.portfolio:
                for each in myRedis.return_positions("stock"):
                    if each in redisAllDataPull:
                        redisFilterData[each] = redisAllDataPull[each]
                        equities.append(each)
                for each in myRedis.return_positions("option"):
                    if each in redisAllDataPull:
                        redisFilterData[each] = redisAllDataPull[each]
                        equities.append(each)
            elif 'Speculation' in args.portfolio:
                for each in myRedis.return_details("My:speculation_stocks"):
                    if each in redisAllDataPull:
                        redisFilterData[each] = redisAllDataPull[each]
                        equities.append(each)
            elif 'Others' in args.portfolio:
                for each in myRedis.return_details("My:other_stocks"):
                    if each in redisAllDataPull:
                        redisFilterData[each] = redisAllDataPull[each]
                        equities.append(each)

            # Deduplicate and sort according to args.sort
            unique_equities = set(equities)
            if 'Percent' in args.sort:
                sorted_items = sorted(
                    (redisFilterData[sym] for sym in unique_equities if sym in redisFilterData),
                    key=lambda item: item.get("change_percent", 0),
                    reverse=True
                )
                equities = [item["symbol"] for item in sorted_items]
            else:
                equities = sorted(unique_equities)

            ################################################################
            # THIS IS WHERE WE CALCULATE THE DATA TO BE DISPLAYED
            ################################################################

            # Apply incoming Sync message when one arrives, without locking out manual scrolling
            if (SerialModuleEnabled or UDPacketModuleEnabled) and 'Sync' in args.auto:
                if last_received_message:
                    if last_received_message in equities:
                        if not args.equity or args.equity[0] != last_received_message:
                            args.equity = [last_received_message]
                            textStockSetTime = time.time()
                            last_stock_change_time = time.time()
                    last_received_message = None

            if equities:
                if not args.equity or args.equity[0] not in equities:
                    args.equity = [equities[0]]
                    last_stock_change_time = time.time()

                # Auto-advance stock when auto-scrolling is enabled ('Yes')
                if 'Yes' in args.auto and (time.time() - last_stock_change_time >= float(args.refresh)):
                    index = (equities.index(args.equity[0]) + 1) % len(equities)
                    args.equity = [equities[index]]
                    last_stock_change_time = time.time()
                    textStockSetTime = time.time()
                    prGreen(f"Auto-advancing to {args.equity[0]}")

                displayStock = args.equity[0]
            else:
                displayStock = None

            if displayStock is None:
                highPrice = 0
                lowPrice = 0
                stock_52_week_high = 0
                stock_52_week_low = 0
                currentPrice = 0
            else:
                highPrice = redisAllDataPull[displayStock]['52_week_high']
                lowPrice = redisAllDataPull[displayStock]['52_week_low']
                stock_52_week_high = redisAllDataPull[displayStock]['52_week_high']
                stock_52_week_low = redisAllDataPull[displayStock]['52_week_low']
                currentPrice = redisAllDataPull[displayStock]['price']
            largestDate = 0

            positions_details = myRedis.return_details(f"My:{last_three}:positions_details")
            if positions_details and "securitiesAccount" in positions_details:
                for each in positions_details["securitiesAccount"].get("positions", []):
                    if each["instrument"]["assetType"] == "OPTION":
                        if each["instrument"]["underlyingSymbol"] == displayStock:
                            optionSymbol = each["instrument"]["symbol"]
                            strike = float(optionSymbol[13:21])/1000
                            highPrice = max(highPrice, strike)
                            lowPrice = min(lowPrice, strike)
                            expirationDate = optionSymbol[6:12]
                            largestDate = str(max(int(largestDate), int(expirationDate)))
                            last_year = max(last_year, int(f'20{expirationDate[0:2]}'))
                            years.append(int(f'20{expirationDate[0:2]}'))
                            years = sorted(set(years))

            if displayStock is None:
                all_option_dates = {}
                stock_history_candles = []
            else:
                all_option_dates = (myRedis.return_details("All:stock_option_dates") or {}).get(displayStock, {})
                stock_history = myRedis.return_details("My:stock_history") or stock_history
                stock_history_candles = stock_history.get(displayStock, {}).get('candles', [])

            # Compute oldest timestamp from the current stock's candles (fallback to default_timecheck)
            timecheck = int(datetime.datetime.now().timestamp()*1000)
            if stock_history_candles:
                for each in stock_history_candles:
                    if each['datetime'] < timecheck:
                        timecheck = each['datetime']
            else:
                timecheck = default_timecheck

            stockList = [redisFilterData[each] for each in redisFilterData]
            if 'Name' in args.sort:
                stocksSorted = sorted(stockList, key=lambda item: item["symbol"])
            elif 'Percent' in args.sort:
                stocksSorted = sorted(stockList, key=lambda item: item["change_percent"])

            background = (0,0,0)

            ################################################################
            # THIS IS WHERE WE VISUALIZE THE DATA ON THE SCREEN
            ################################################################

            oldest_date = {}             
            pygame.draw.rect(display_surface, background, (0,0,surface_x,surface_y),width=0)
            pygame.draw.rect(display_surface, (100,100,0), (50,20,surface_x-50-20,surface_y-20-40),width=2)
            
            test_x += moving_x
            test_y += moving_y

            font = pygame.font.Font('freesansbold.ttf', 15)
            textProgram = font.render("Stock History", True, white, background)
            textProgramRect = textProgram.get_rect()
            textProgramRect.centerx = 400 * surface_x / 800 
            textProgramRect.centery = 10 * surface_y / 480
            display_surface.blit(textProgram, textProgramRect)

            # Stock, top left
            font = pygame.font.Font('freesansbold.ttf', 15)
            textStock = font.render(f"{displayStock}", True, yellow, background)
            textStockRect = textStock.get_rect()
            textStockRect.left = 5 * surface_x / 800 
            textStockRect.centery = 10 / 480 * surface_y
            display_surface.blit(textStock, textStockRect)

            # high price, on the top
            font = pygame.font.Font('freesansbold.ttf', 15)
            textPriceHigh = font.render(f"{highPrice:.2f}", True, white, background)
            textPriceHighRect = textPriceHigh.get_rect()
            textPriceHighRect.left = 5 * surface_x / 800 
            textPriceHighRect.centery = 35 / 480 * surface_y
            display_surface.blit(textPriceHigh, textPriceHighRect)

            # low price, on the bottom
            font = pygame.font.Font('freesansbold.ttf', 15)
            textPriceLow = font.render(f"{lowPrice:.2f}", True, white, background)
            textPriceLowRect = textPriceLow.get_rect()
            textPriceLowRect.left = 5 * surface_x / 800 
            textPriceLowRect.centery = 425 / 480 * surface_y
            display_surface.blit(textPriceLow, textPriceLowRect)

            # 52-week high line & label
            font = pygame.font.Font('freesansbold.ttf', 15)
            textPrice52High = font.render(f"{stock_52_week_high:.2f}", True, cyan, background)
            textPrice52HighRect = textPrice52High.get_rect()
            if highPrice - lowPrice != 0:
                textPrice52HighRect.centery = textPriceLowRect.centery + (stock_52_week_high - lowPrice) * (textPriceHighRect.centery - textPriceLowRect.centery) / (highPrice - lowPrice)
            else:
                textPrice52HighRect.centery = textPriceLowRect.centery

            textPrice52HighRect.left = 5 * surface_x / 800 
            display_surface.blit(textPrice52High, textPrice52HighRect)
            leftside = int(50 * surface_x / 800)
            rightside = int(778 * surface_x / 800)
            step52 = max(1, rightside // max(1, int(80 * surface_x / 800)))
            for xskip in range(leftside, rightside, step52):
                pygame.draw.line(display_surface, cyan, (xskip, textPrice52HighRect.centery), (xskip+(5 * surface_x / 800), textPrice52HighRect.centery), 1)

            # 52-week low line & label
            font = pygame.font.Font('freesansbold.ttf', 15)
            textPrice52Low = font.render(f"{stock_52_week_low:.2f}", True, cyan, background)
            textPrice52LowRect = textPrice52Low.get_rect()
            if highPrice - lowPrice != 0:
                textPrice52LowRect.centery = textPriceLowRect.centery + (stock_52_week_low - lowPrice) * (textPriceHighRect.centery - textPriceLowRect.centery) / (highPrice - lowPrice)
            else:
                textPrice52LowRect.centery = textPriceLowRect.centery
            textPrice52LowRect.left = 5
            display_surface.blit(textPrice52Low, textPrice52LowRect)
            for xskip in range(leftside, rightside, step52):
                pygame.draw.line(display_surface, cyan, (xskip, textPrice52LowRect.centery), (xskip+(5 * surface_x / 800), textPrice52LowRect.centery), 1)

            # current price, proportional to the high and low price
            font = pygame.font.Font('freesansbold.ttf', 15)
            textPriceCur = font.render(f"{currentPrice:.2f}", True, yellow, background)
            textPriceCurRect = textPriceCur.get_rect()
            if highPrice - lowPrice != 0:
                textPriceCurRect.centery = textPriceLowRect.centery + (currentPrice - lowPrice) * (textPriceHighRect.centery - textPriceLowRect.centery) / (highPrice - lowPrice)
            else:
                textPriceCurRect.centery = textPriceLowRect.centery
            textPriceCurRect.left = 5
            display_surface.blit(textPriceCur, textPriceCurRect)
            stepCur = max(1, rightside // max(1, int(30 * surface_x / 800)))
            for xskip in range(leftside, rightside, stepCur):
                pygame.draw.line(display_surface, yellow, (xskip, textPriceCurRect.centery), (xskip+(10 * surface_x / 800), textPriceCurRect.centery), 1)

            # Current date, on the right
            font = pygame.font.Font('freesansbold.ttf', 15)
            today = datetime.date.today()
            current_date = {}
            current_date['month'] = today.month
            current_date['day'] = today.day
            current_date['year'] = today.year
            current_date['timestamp'] = int(datetime.datetime(today.year, today.month, today.day, 0,0,0).timestamp()*1000)
            textDate0 = font.render(f"{current_date['month']}/{current_date['day']}", True, white, background)
            textDateRect0 = textDate0.get_rect()
            textDateRect0.center = (780 * surface_x / 800, 450 / 480 * surface_y)
            current_date['x'] = textDateRect0.centerx
            display_surface.blit(textDate0, textDateRect0)

            # Earliest date, on the left
            font = pygame.font.Font('freesansbold.ttf', 15)
            first_date = datetime.datetime.fromtimestamp(timecheck/1000)

            oldest_date['month'] = first_date.month
            oldest_date['day'] = first_date.day
            oldest_date['year'] = first_date.year
            oldest_date['timestamp'] = int(first_date.timestamp()*1000)

            textDateN = font.render(f"{oldest_date['month']}/{oldest_date['day']}", True, white, background)
            textDateRectN = textDateN.get_rect()
            textDateRectN.center = (50 * surface_x / 800, 450 / 480 * surface_y)
            oldest_date['x'] = textDateRectN.centerx
            display_surface.blit(textDateN, textDateRectN)

            time_span = current_date['timestamp'] - oldest_date['timestamp']
            for each_candle in stock_history_candles:
                if time_span != 0:
                    circlex = 50 * surface_x / 800 + (each_candle['datetime'] - oldest_date['timestamp']) * (current_date['x'] - oldest_date['x']) / time_span
                else:
                    circlex = 50 * surface_x / 800

                if highPrice - lowPrice != 0:
                    circley_close = textPriceLowRect.centery + (each_candle['close'] - lowPrice) * (textPriceHighRect.centery - textPriceLowRect.centery) / (highPrice - lowPrice)
                    circley_open = textPriceLowRect.centery + (each_candle['open'] - lowPrice) * (textPriceHighRect.centery - textPriceLowRect.centery) / (highPrice - lowPrice)
                    circley_high = textPriceLowRect.centery + (each_candle['high'] - lowPrice) * (textPriceHighRect.centery - textPriceLowRect.centery) / (highPrice - lowPrice)
                    circley_low = textPriceLowRect.centery + (each_candle['low'] - lowPrice) * (textPriceHighRect.centery - textPriceLowRect.centery) / (highPrice - lowPrice)
                else:
                    circley_close = textPriceLowRect.centery 
                    circley_open = textPriceLowRect.centery 
                    circley_high = textPriceLowRect.centery 
                    circley_low = textPriceLowRect.centery 

                circleSize = 3
                circleColor = (128,128,128)
                pygame.draw.circle(display_surface, circleColor, (circlex,circley_high), circleSize, draw_top_left=0, draw_top_right=0, draw_bottom_left=1, draw_bottom_right=1)
                pygame.draw.circle(display_surface, circleColor, (circlex,circley_low), circleSize, draw_top_left=1, draw_top_right=1, draw_bottom_left=0, draw_bottom_right=0)
                pygame.draw.line(display_surface, circleColor, (circlex, circley_high), (circlex, circley_low), 1)
                if each_candle['close'] > each_candle['open']:
                    circleColor = (0,255,0)
                elif each_candle['close'] < each_candle['open']:
                    circleColor = (255,0,0)
                pygame.draw.circle(display_surface, circleColor, (circlex,circley_close), circleSize, draw_top_left=0, draw_top_right=1, draw_bottom_left=0, draw_bottom_right=1)
                pygame.draw.circle(display_surface, circleColor, (circlex,circley_open), circleSize, draw_top_left=1, draw_top_right=0, draw_bottom_left=1, draw_bottom_right=0)

            if args.equity and args.equity[0] is not None:
                if time.time() - textPortfolioSetTime < time_to_show_text:
                    font2 = pygame.font.Font('freesansbold.ttf', 30)
                    textPortfolio = font2.render(f'Portfolio shown is {args.portfolio[0]}', True, yellow, background)
                    textPortfolioRect = textPortfolio.get_rect()
                    x, y = display_surface.get_size()
                    cx = x * 2/3
                    PortfolioOption = {'All':1,'Stocks':2,'Options':3,'Both':4,'Speculation':5,'Others':6}
                    cy = y * PortfolioOption[args.portfolio[0]]/7
                    textPortfolioRect.center = (cx, cy)
                    display_surface.blit(textPortfolio, textPortfolioRect)

                if time.time() - textSortSetTime < time_to_show_text:
                    font2 = pygame.font.Font('freesansbold.ttf', 30)
                    textSort = font2.render(f'Sort by {args.sort[0]}', True, yellow, background)
                    textSortRect = textSort.get_rect()
                    x, y = display_surface.get_size()
                    cx = x * 1/3
                    SortOption = {'Name':3,'Percent':4}
                    cy = y * SortOption[args.sort[0]]/7
                    textSortRect.center = (cx, cy)
                    display_surface.blit(textSort, textSortRect)

                if time.time() - textAutoCheckTime < time_to_show_text:
                    font2 = pygame.font.Font('freesansbold.ttf', 30)
                    textSort = font2.render(f'Auto scrolling: {args.auto[0]}', True, yellow, background)
                    textSortRect = textSort.get_rect()
                    x, y = display_surface.get_size()
                    cx = x * 1/3
                    SortOption = {'Yes':3,'No':4,'Sync':5}
                    cy = y * SortOption[args.auto[0]]/7
                    textSortRect.center = (cx, cy)
                    display_surface.blit(textSort, textSortRect)

                if time.time() - textStockSetTime < time_to_show_text and args.equity[0] in equities:
                    font2 = pygame.font.Font('freesansbold.ttf', 30)
                    textSort = font2.render(f'Now showing {args.equity[0]}', True, yellow, background)
                    textSortRect = textSort.get_rect()
                    x, y = display_surface.get_size()
                    cx = x * 1/2
                    cy = y * (equities.index(args.equity[0])+1)/(len(equities)+1)
                    textSortRect.center = (cx, cy)
                    display_surface.blit(textSort, textSortRect)

            pygame.display.update()

            moving_x = 0
            moving_y = 0

            action = 0
            for event in pygame.event.get():
                if event.type == pygame.VIDEORESIZE:
                    surface_x, surface_y = event.size
                    display_surface = pygame.display.set_mode((surface_x, surface_y), pygame.RESIZABLE)
                    print('Resized to', surface_x, surface_y)

                if event.type == pygame.MOUSEBUTTONDOWN:
                    if pygame.mouse.get_pressed()[0]:
                        action = 6
                        prYellow("Left mouse button clicked")
                    if pygame.mouse.get_pressed()[1]:
                        action = 21
                        prYellow("Middle mouse button clicked")
                    if pygame.mouse.get_pressed()[2]:
                        action = -1
                        prYellow("Right mouse button clicked")
                if event.type == pygame.MOUSEWHEEL:
                    if event.y < 0:
                        action = 22
                        prYellow("Wheel rolled down")
                    if event.y > 0:
                        action = 21
                        prYellow("Wheel rolled up")
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_UP:
                        moving_y = -1
                        prYellow("Up key pressed")
                    if event.key == pygame.K_DOWN:
                        moving_y = 1
                        prYellow("Down key pressed")
                    if event.key == pygame.K_LEFT:  
                        moving_x = -1
                        prYellow("Left key pressed")
                    if event.key == pygame.K_RIGHT:
                        moving_x = 1
                        prYellow("Right key pressed")

                    if event.key == pygame.K_1:
                        action = 1
                        prYellow("1 key pressed")
                    if event.key == pygame.K_2:
                        if event.mod & pygame.KMOD_LSHIFT or event.mod & pygame.KMOD_RSHIFT:
                            action = 22
                            prYellow("shift 2 key pressed")
                        else:
                            action = 21
                            prYellow("2 key pressed")
                    if event.key == pygame.K_3:
                        if event.mod & pygame.KMOD_LSHIFT or event.mod & pygame.KMOD_RSHIFT:
                            action = 32
                            prYellow("shift 3 key pressed")
                        else:
                            action = 31
                            prYellow("3 key pressed")
                    if event.key == pygame.K_ESCAPE:
                        action = -1
                        prYellow("Escape key pressed")
                if event.type == pygame.QUIT:
                    prGreen("Quit event detected")
                    action = -1

            if action == 1:
                textSortSetTime = time.time()
                if 'Name' in args.sort:
                    args.sort = ['Percent']
                    prGreen("Now sorting by Percent")
                elif 'Percent' in args.sort:
                    args.sort = ['Name']
                    prGreen("Now sorting by Name")

            if action == 6:
                textAutoCheckTime = time.time()
                if 'No' in args.auto:
                    args.auto = ['Yes']
                    last_stock_change_time = time.time()
                    prRed("Now auto scrolling")
                elif 'Sync' in args.auto:
                    args.auto = ['No']
                    prRed("Now NOT auto scrolling")
                elif 'Yes' in args.auto:
                    if SerialModuleEnabled:
                        args.auto = ['Sync']
                        prRed("Now syncing to Serial Input")
                    elif UDPacketModuleEnabled:
                        args.auto = ['Sync']
                        prRed("Now syncing to UDP Input")
                    else:
                        args.auto = ['No']
                        prRed("Now NOT auto scrolling")

            if action == 31:
                textPortfolioSetTime = time.time()
                if 'All' in args.portfolio:
                    args.portfolio = ['Stocks']
                elif 'Stocks' in args.portfolio:
                    args.portfolio = ['Options']
                elif 'Options' in args.portfolio:
                    args.portfolio = ['Both']
                elif 'Both' in args.portfolio:
                    args.portfolio = ['Speculation']
                elif 'Speculation' in args.portfolio:
                    args.portfolio = ['Others']
                elif 'Others' in args.portfolio:
                    args.portfolio = ['All']
                prGreen(f"Now showing {args.portfolio[0]}")

            if action == 32:
                textPortfolioSetTime = time.time()
                if 'Others' in args.portfolio:
                    args.portfolio = ['Speculation']
                elif 'Speculation' in args.portfolio:
                    args.portfolio = ['Both']
                elif 'Both' in args.portfolio:
                    args.portfolio = ['Options']
                elif 'Options' in args.portfolio:
                    args.portfolio = ['Stocks']
                elif 'Stocks' in args.portfolio:
                    args.portfolio = ['All']
                elif 'All' in args.portfolio:
                    args.portfolio = ['Others']
                prGreen(f"Now showing {args.portfolio[0]}")

            if action == 21:
                textStockSetTime = time.time()
                last_stock_change_time = time.time()
                if equities and args.equity and args.equity[0] in equities:
                    index = (equities.index(args.equity[0]) + 1) % len(equities)
                    args.equity = [equities[index]]
                    prGreen(f"Now showing {args.equity[0]}")

            if action == 22:
                textStockSetTime = time.time()
                last_stock_change_time = time.time()
                if equities and args.equity and args.equity[0] in equities:
                    index = (equities.index(args.equity[0]) - 1) % len(equities)
                    args.equity = [equities[index]]
                    prGreen(f"Now showing {args.equity[0]}")

            if action == -1:
                prGreen("Exiting program")
                stop_threads.value = True
                done = True
                print('stop_threads')
                print(stop_threads.value)
                print('done')
                print(done)
                p1.join()
                pygame.display.quit()
                pygame.quit()

