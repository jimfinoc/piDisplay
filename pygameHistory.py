import pygame
import datetime
import time
import random
import math
import glob
import platform
from multiprocessing import Process, Value, Manager
import json
import copy
import argparse
import os
import sys
from dotenv import load_dotenv

load_dotenv(".env")
last_three = os.getenv("last_three")

SerialModuleEnabled = False
UDPacketModuleEnabled = False
UDP_ip = "0.0.0.0"
UDP_port = 12345

time_between_redis_pulls = 1
time_to_show_text = 2

parser = argparse.ArgumentParser()
parser.add_argument("-s", "--sort", choices=['Name', 'Percent'], default='Name', help="Sort stocks by Name or Percent")
parser.add_argument("-p", "--portfolio", choices=['All', 'Stocks', 'Options', 'Both', 'Speculation', 'Others'], default='Options', help="Which portfolio to show")
parser.add_argument("-e", "--equity", type=str, default="", help="Stock (equity) symbol; overrides auto mode if specified")
parser.add_argument("-a", "--auto", choices=['Yes', 'No', 'Sync'], default='Sync', help="Automatically select next stock or sync via Serial/UDP")
parser.add_argument("-r", "--refresh", type=float, default=10.0, help="Time in seconds to advance to the next stock")
parser.add_argument("--serial-port", type=str, default="", help="Explicit serial port path (auto-detected if omitted)")
parser.add_argument("--baudrate", type=int, default=9600, help="Serial baud rate")
args = parser.parse_args()

# Normalize CLI args into lists for compatibility with toggle logic
args.sort = [args.sort] if isinstance(args.sort, str) else args.sort
args.portfolio = [args.portfolio] if isinstance(args.portfolio, str) else args.portfolio
args.auto = [args.auto] if isinstance(args.auto, str) else args.auto

if args.equity:
    args.equity = [args.equity.strip().upper()]
    args.auto = ['No']
else:
    args.equity = []


def prRed(skk): print(f"\033[91m {skk}\033[00m")
def prGreen(skk): print(f"\033[92m {skk}\033[00m")
def prYellow(skk): print(f"\033[93m {skk}\033[00m")
def prCyan(skk): print(f"\033[96m {skk}\033[00m")


def load_font(size):
    try:
        return pygame.font.Font('freesansbold.ttf', size)
    except Exception:
        return pygame.font.SysFont('DejaVuSans,Helvetica,Arial', size, bold=True)


def detect_serial_port(explicit_port=""):
    if explicit_port:
        return explicit_port
    system = platform.system()
    candidates = []
    if system == "Darwin":
        candidates.extend(sorted(glob.glob("/dev/cu.usbserial*")))
        candidates.extend(sorted(glob.glob("/dev/cu.usbmodem*")))
    else:
        for fixed in ["/dev/serial0", "/dev/ttyS0", "/dev/ttyAMA0"]:
            if os.path.exists(fixed):
                candidates.append(fixed)
        candidates.extend(sorted(glob.glob("/dev/ttyUSB*")))
        candidates.extend(sorted(glob.glob("/dev/ttyACM*")))
    return candidates[0] if candidates else None


def safe_get_positions(redis_conn, asset_type):
    try:
        return redis_conn.return_positions(asset_type) or []
    except (TypeError, KeyError, AttributeError) as exc:
        prYellow(f"Warning: Could not fetch '{asset_type}' positions ({exc})")
        return []


def redisPullDataFunction(lock, shared_dict, stop_threads):
    from stockDataFunctions import RedisConnection
    worker_redis = RedisConnection()
    worker_redis.connect()

    local_stop = False
    start = 0.0  # Pull immediately on startup
    while not local_stop:
        try:
            if time.time() - start >= time_between_redis_pulls:
                start = time.time()
                try:
                    temp = worker_redis.return_details("My:quotes")
                    with lock:
                        local_stop = stop_threads.value
                        if temp is not None:
                            shared_dict.clear()
                            shared_dict.update(temp)
                except (FileNotFoundError, BrokenPipeError, EOFError):
                    break
                except Exception as exc:
                    prRed(f"Redis worker pull error: {exc}")
                    with lock:
                        local_stop = stop_threads.value
            else:
                with lock:
                    local_stop = stop_threads.value
                time.sleep(0.05)
        except (FileNotFoundError, BrokenPipeError, EOFError):
            break
    prRed('Stop printing')


if __name__ == '__main__':
    if not os.path.isfile(".env"):
        print("No .env file found, please create one with your API keys")
        raise SystemExit(1)

    from stockDataFunctions import RedisConnection
    myRedis = RedisConnection()
    myRedis.connect()

    current_os = platform.system()
    print('OS:', current_os)
    print('args.sort:', args.sort)
    print('args.portfolio:', args.portfolio)
    print('args.equity:', args.equity)
    print('args.auto:', args.auto)
    print('args.refresh:', args.refresh)
    print()

    ser = None
    sock = None

    try:
        import serial
        port_path = detect_serial_port(args.serial_port)
        if not port_path:
            raise FileNotFoundError("No serial device found")
        ser = serial.Serial(port_path, args.baudrate, timeout=0)
        SerialModuleEnabled = True
        print(f"Serial module enabled on {port_path} @ {args.baudrate}.")

        def receive_data():
            if ser and ser.in_waiting > 0:
                received_bytes = ser.readline()
                try:
                    decoded_data = received_bytes.decode('utf-8').strip().upper()
                    if decoded_data:
                        print(f"Received Serial: {decoded_data}")
                        return decoded_data
                except UnicodeDecodeError:
                    print(f"Received non-UTF-8 data: {received_bytes}")
            return None
    except Exception as serial_err:
        print(f"Serial unavailable ({serial_err}). Falling back to UDP.")
        try:
            import socket
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((UDP_ip, UDP_port))
            sock.setblocking(False)
            UDPacketModuleEnabled = True
            print(f"UDP Socket module enabled. Listening on {UDP_ip}:{UDP_port}")
        except Exception as udp_err:
            print(f"UDP Socket unavailable ({udp_err}). Not communicating via UDP.")
    print()

    is_mac = sys.platform == "darwin"

    if is_mac:
        # macOS requires full pygame.init() to initialize Cocoa/Quartz events and fonts
        pygame.init()
    else:
        # Raspberry Pi: try Desktop (wayland/x11) first, then Console (kmsdrm)
        for driver in ("wayland", "x11", "kmsdrm"):
            os.environ["SDL_VIDEODRIVER"] = driver
            pygame.init()
            if pygame.display.get_init():
                print(f"Initialized Pygame on Pi using driver: {driver}")
                break
            pygame.quit()
        else:
            os.environ.pop("SDL_VIDEODRIVER", None)
            pygame.init()

    pygame.display.set_caption("Stock History Viewer")

    textPortfolioSetTime = 0.0
    textSortSetTime = 0.0
    textAutoCheckTime = 0.0
    textStockSetTime = 0.0
    last_stock_change_time = time.time()

    with Manager() as manager:
        temp_dict = manager.dict()
        lock = manager.Lock()

        stop_threads = Value('b', False)
        p1 = Process(target=redisPullDataFunction, args=(lock, temp_dict, stop_threads))
        p1.start()

        try:
            size = pygame.display.get_desktop_sizes()
            primary_size = size[0] if size else (800, 480)
            if primary_size == (3440, 1440):
                my_screen_size = 10
                my_screen = "Widescreen Big Monitor"
            elif primary_size == (1920, 1080):
                my_screen_size = 11
                my_screen = "Standard Monitor"
            elif primary_size in [(800, 480), (480, 800)]:
                my_screen_size = 21
                my_screen = "Pi Touchscreen 1 Monitor"
            elif primary_size in [(1280, 720), (720, 1280)]:
                my_screen_size = 22
                my_screen = "Pi Touchscreen 2 Monitor"
            else:
                my_screen_size = 0
                my_screen = "Standard / Custom Window"

            print("Looks like you are using a", my_screen)
            print("Your screen size is", primary_size)

            # Fullscreen only on Linux (Raspberry Pi OS); windowed on macOS
            if not is_mac:
                screen_width, screen_height = primary_size
                flags = pygame.FULLSCREEN | pygame.SCALED | pygame.NOFRAME
                pygame.mouse.set_visible(False)
            else:
                screen_width = 800
                screen_height = 480
                flags = pygame.RESIZABLE

            display_surface = pygame.display.set_mode((screen_width, screen_height), flags)
            pygame.event.pump()  # Ensure macOS Cocoa/Metal registers and presents the window immediately
            print(pygame.display.Info())

            surface_x, surface_y = display_surface.get_size()
            print('surface_x:', surface_x, 'surface_y:', surface_y)

            white = (255, 255, 255)
            yellow = (255, 255, 0)
            red = (128, 0, 0)
            green = (0, 128, 0)
            blue = (0, 0, 128)
            cyan = (0, 255, 255)
            black = (0, 0, 0)
            background = black

            done = False
            clock = pygame.time.Clock()
            moving_x = 0
            moving_y = 0
            displayStock = None
            highPrice = 0
            lowPrice = 0
            stock_52_week_high = 0
            stock_52_week_low = 0
            currentPrice = 0
            largestDate = 0
            last_year = 0

            stock_history = myRedis.return_details("My:stock_history") or {}
            last_history_refresh = time.time()
            last_received_message = None

            while not done:
                clock.tick(30)
                today = datetime.date.today()
                one_year_ago_date = today - datetime.timedelta(days=365)
                one_year_ago_ms = int(
                    datetime.datetime(
                        one_year_ago_date.year,
                        one_year_ago_date.month,
                        one_year_ago_date.day,
                        0, 0, 0
                    ).timestamp() * 1000
                )
                current_year = today.year
                years = [current_year]
                equities = []
                redisFilterData = {}

                with lock:
                    redisAllDataPull = copy.deepcopy(dict(temp_dict))

                if time.time() - last_history_refresh > 30:
                    refreshed_history = myRedis.return_details("My:stock_history")
                    if refreshed_history:
                        stock_history = refreshed_history
                    last_history_refresh = time.time()

                if SerialModuleEnabled:
                    received_message = receive_data()
                    if received_message:
                        last_received_message = received_message

                if UDPacketModuleEnabled and sock is not None:
                    try:
                        data, addr = sock.recvfrom(1024)
                        received_message = data.decode('utf-8').strip().upper()
                        print(f"Received UDP packet: {received_message} from {addr}")
                        if received_message:
                            last_received_message = received_message
                    except BlockingIOError:
                        pass
                    except Exception:
                        pass

                list_of_symbol_open_orders = []
                My_open_orders = myRedis.return_orders("open") or []
                for each in My_open_orders:
                    for each_leg in each.get("orderLegCollection", []):
                        if each_leg.get("orderLegType") == "OPTION":
                            list_of_symbol_open_orders.append(each_leg["instrument"]["symbol"])

                if 'All' in args.portfolio:
                    for each in redisAllDataPull:
                        redisFilterData[each] = redisAllDataPull[each]
                        equities.append(each)
                elif 'Stocks' in args.portfolio:
                    for each in safe_get_positions(myRedis, "stock"):
                        if each in redisAllDataPull:
                            redisFilterData[each] = redisAllDataPull[each]
                            equities.append(each)
                elif 'Options' in args.portfolio:
                    for each in safe_get_positions(myRedis, "option"):
                        if each in redisAllDataPull:
                            redisFilterData[each] = redisAllDataPull[each]
                            equities.append(each)
                elif 'Both' in args.portfolio:
                    for each in safe_get_positions(myRedis, "stock"):
                        if each in redisAllDataPull:
                            redisFilterData[each] = redisAllDataPull[each]
                            equities.append(each)
                    for each in safe_get_positions(myRedis, "option"):
                        if each in redisAllDataPull:
                            redisFilterData[each] = redisAllDataPull[each]
                            equities.append(each)
                elif 'Speculation' in args.portfolio:
                    for each in (myRedis.return_details("My:speculation_stocks") or []):
                        if each in redisAllDataPull:
                            redisFilterData[each] = redisAllDataPull[each]
                            equities.append(each)
                elif 'Others' in args.portfolio:
                    for each in (myRedis.return_details("My:other_stocks") or []):
                        if each in redisAllDataPull:
                            redisFilterData[each] = redisAllDataPull[each]
                            equities.append(each)

                unique_equities = set(equities)
                if 'Percent' in args.sort:
                    equities = sorted(
                        unique_equities,
                        key=lambda sym: redisFilterData.get(sym, {}).get("change_percent", 0),
                        reverse=True
                    )
                else:
                    equities = sorted(unique_equities)

                ################################################################
                # SYNC, AUTO-SCROLL, AND EQUITY SELECTION LOGIC
                ################################################################
                if (SerialModuleEnabled or UDPacketModuleEnabled) and 'Sync' in args.auto:
                    if last_received_message:
                        if last_received_message in equities:
                            if not args.equity or args.equity[0] != last_received_message:
                                args.equity = [last_received_message]
                                textStockSetTime = time.time()
                                last_stock_change_time = time.time()
                                prGreen(f"Synced to {last_received_message}")
                        else:
                            prYellow(f"Received {last_received_message}, not in current portfolio ({args.portfolio[0]})")
                        last_received_message = None

                if equities:
                    if not args.equity or args.equity[0] not in equities:
                        args.equity = [equities[0]]
                        last_stock_change_time = time.time()

                    if 'Yes' in args.auto and (time.time() - last_stock_change_time >= float(args.refresh)):
                        index = (equities.index(args.equity[0]) + 1) % len(equities)
                        args.equity = [equities[index]]
                        last_stock_change_time = time.time()
                        textStockSetTime = time.time()
                        prGreen(f"Auto-advancing to {args.equity[0]}")

                    displayStock = args.equity[0]
                else:
                    displayStock = None

                if displayStock is None or displayStock not in redisAllDataPull:
                    highPrice = 0
                    lowPrice = 0
                    stock_52_week_high = 0
                    stock_52_week_low = 0
                    currentPrice = 0
                else:
                    quote_data = redisAllDataPull[displayStock]
                    highPrice = quote_data.get('52_week_high', 0)
                    lowPrice = quote_data.get('52_week_low', 0)
                    stock_52_week_high = quote_data.get('52_week_high', 0)
                    stock_52_week_low = quote_data.get('52_week_low', 0)
                    currentPrice = quote_data.get('price', 0)
                largestDate = 0

                positions_details = myRedis.return_details(f"My:{last_three}:positions_details") or {}
                positions_list = positions_details.get("securitiesAccount", {}).get("positions", [])
                for each in positions_list:
                    if each.get("instrument", {}).get("assetType") == "OPTION":
                        if each["instrument"].get("underlyingSymbol") == displayStock:
                            optionSymbol = each["instrument"]["symbol"]
                            strike = float(optionSymbol[13:21]) / 1000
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
                    option_dates_map = myRedis.return_details("All:stock_option_dates") or {}
                    all_option_dates = option_dates_map.get(displayStock, {})
                    raw_candles = stock_history.get(displayStock, {}).get('candles', [])
                    # Keep only candles from the last 1 year (365 days)
                    stock_history_candles = [
                        c for c in raw_candles if c.get('datetime', 0) >= one_year_ago_ms
                    ]

                timecheck = int(datetime.datetime.now().timestamp() * 1000)
                for each in stock_history_candles:
                    if each['datetime'] < timecheck:
                        timecheck = each['datetime']
                    if highPrice > 0:
                        highPrice = max(highPrice, each.get('high', highPrice))
                    if lowPrice > 0:
                        lowPrice = min(lowPrice, each.get('low', lowPrice))

                ################################################################
                # VISUALIZE DATA ON SCREEN
                ################################################################
                oldest_date = {}
                pygame.draw.rect(display_surface, background, (0, 0, surface_x, surface_y), width=0)
                pygame.draw.rect(display_surface, (100, 100, 0), (50, 20, surface_x - 70, surface_y - 60), width=2)

                font = load_font(15)
                textProgram = font.render("Stock History", True, white, background)
                textProgramRect = textProgram.get_rect()
                textProgramRect.centerx = 400 * surface_x / 800
                textProgramRect.centery = 10 * surface_y / 480
                display_surface.blit(textProgram, textProgramRect)

                # Stock, top left
                textStock = font.render(f"{displayStock or 'Loading...'}", True, yellow, background)
                textStockRect = textStock.get_rect()
                textStockRect.left = 5 * surface_x / 800
                textStockRect.centery = 10 / 480 * surface_y
                display_surface.blit(textStock, textStockRect)

                # High price, top left
                textPriceHigh = font.render(f"{highPrice:.2f}", True, white, background)
                textPriceHighRect = textPriceHigh.get_rect()
                textPriceHighRect.left = 5 * surface_x / 800
                textPriceHighRect.centery = 35 / 480 * surface_y
                display_surface.blit(textPriceHigh, textPriceHighRect)

                # Low price, bottom left
                textPriceLow = font.render(f"{lowPrice:.2f}", True, white, background)
                textPriceLowRect = textPriceLow.get_rect()
                textPriceLowRect.left = 5 * surface_x / 800
                textPriceLowRect.centery = 425 / 480 * surface_y
                display_surface.blit(textPriceLow, textPriceLowRect)

                # 52-week high
                textPrice52High = font.render(f"{stock_52_week_high:.2f}", True, cyan, background)
                textPrice52HighRect = textPrice52High.get_rect()
                if highPrice - lowPrice != 0:
                    textPrice52HighRect.centery = textPriceLowRect.centery + (stock_52_week_high - lowPrice) * (textPriceHighRect.centery - textPriceLowRect.centery) / (highPrice - lowPrice)
                else:
                    textPrice52HighRect.centery = textPriceHighRect.centery
                textPrice52HighRect.left = 5 * surface_x / 800
                display_surface.blit(textPrice52High, textPrice52HighRect)
                leftside = int(50 * surface_x / 800)
                rightside = int(778 * surface_x / 800)
                step_52 = max(1, rightside // max(1, int(80 * surface_x / 800)))
                for xskip in range(leftside, rightside, step_52):
                    pygame.draw.line(display_surface, cyan, (xskip, textPrice52HighRect.centery), (xskip + (5 * surface_x / 800), textPrice52HighRect.centery), 1)

                # 52-week low
                textPrice52Low = font.render(f"{stock_52_week_low:.2f}", True, cyan, background)
                textPrice52LowRect = textPrice52Low.get_rect()
                if highPrice - lowPrice != 0:
                    textPrice52LowRect.centery = textPriceLowRect.centery + (stock_52_week_low - lowPrice) * (textPriceHighRect.centery - textPriceLowRect.centery) / (highPrice - lowPrice)
                else:
                    textPrice52LowRect.centery = textPriceLowRect.centery
                textPrice52LowRect.left = 5
                display_surface.blit(textPrice52Low, textPrice52LowRect)
                for xskip in range(leftside, rightside, step_52):
                    pygame.draw.line(display_surface, cyan, (xskip, textPrice52LowRect.centery), (xskip + (5 * surface_x / 800), textPrice52LowRect.centery), 1)

                # Current price
                textPriceCur = font.render(f"{currentPrice:.2f}", True, yellow, background)
                textPriceCurRect = textPriceCur.get_rect()
                if highPrice - lowPrice != 0:
                    textPriceCurRect.centery = textPriceLowRect.centery + (currentPrice - lowPrice) * (textPriceHighRect.centery - textPriceLowRect.centery) / (highPrice - lowPrice)
                else:
                    textPriceCurRect.centery = (textPriceHighRect.centery + textPriceLowRect.centery) / 2
                textPriceCurRect.left = 5
                display_surface.blit(textPriceCur, textPriceCurRect)
                step_cur = max(1, rightside // max(1, int(30 * surface_x / 800)))
                for xskip in range(leftside, rightside, step_cur):
                    pygame.draw.line(display_surface, yellow, (xskip, textPriceCurRect.centery), (xskip + (10 * surface_x / 800), textPriceCurRect.centery), 1)

                # Current date, bottom right
                current_date = {
                    'month': today.month,
                    'day': today.day,
                    'year': today.year,
                    'timestamp': int(datetime.datetime(today.year, today.month, today.day, 0, 0, 0).timestamp() * 1000)
                }
                textDate0 = font.render(f"{current_date['month']}/{current_date['day']}", True, white, background)
                textDateRect0 = textDate0.get_rect()
                textDateRect0.center = (780 * surface_x / 800, 450 / 480 * surface_y)
                current_date['x'] = textDateRect0.centerx
                display_surface.blit(textDate0, textDateRect0)

                # Earliest date, bottom left
                first_date = datetime.datetime.fromtimestamp(timecheck / 1000)
                oldest_date['month'] = first_date.month
                oldest_date['day'] = first_date.day
                oldest_date['year'] = first_date.year
                oldest_date['timestamp'] = int(first_date.timestamp() * 1000)

                textDateN = font.render(f"{oldest_date['month']}/{oldest_date['day']}", True, white, background)
                textDateRectN = textDateN.get_rect()
                textDateRectN.center = (50 * surface_x / 800, 450 / 480 * surface_y)
                oldest_date['x'] = textDateRectN.centerx
                display_surface.blit(textDateN, textDateRectN)

                # Plot historical candles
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
                    circleColor = (128, 128, 128)
                    pygame.draw.circle(display_surface, circleColor, (circlex, circley_high), circleSize, draw_top_left=0, draw_top_right=0, draw_bottom_left=1, draw_bottom_right=1)
                    pygame.draw.circle(display_surface, circleColor, (circlex, circley_low), circleSize, draw_top_left=1, draw_top_right=1, draw_bottom_left=0, draw_bottom_right=0)
                    pygame.draw.line(display_surface, circleColor, (circlex, circley_high), (circlex, circley_low), 1)
                    if each_candle['close'] > each_candle['open']:
                        circleColor = (0, 255, 0)
                    elif each_candle['close'] < each_candle['open']:
                        circleColor = (255, 0, 0)
                    pygame.draw.circle(display_surface, circleColor, (circlex, circley_close), circleSize, draw_top_left=0, draw_top_right=1, draw_bottom_left=0, draw_bottom_right=1)
                    pygame.draw.circle(display_surface, circleColor, (circlex, circley_open), circleSize, draw_top_left=1, draw_top_right=0, draw_bottom_left=1, draw_bottom_right=0)

                # Status overlays
                if args.equity and args.equity[0] is not None:
                    font2 = load_font(30)
                    x, y = display_surface.get_size()

                    if time.time() - textPortfolioSetTime < time_to_show_text:
                        textPortfolio = font2.render(f'Portfolio shown is {args.portfolio[0]}', True, yellow, background)
                        textPortfolioRect = textPortfolio.get_rect()
                        PortfolioOption = {'All': 1, 'Stocks': 2, 'Options': 3, 'Both': 4, 'Speculation': 5, 'Others': 6}
                        textPortfolioRect.center = (x * 2 / 3, y * PortfolioOption[args.portfolio[0]] / 7)
                        display_surface.blit(textPortfolio, textPortfolioRect)

                    if time.time() - textSortSetTime < time_to_show_text:
                        textSort = font2.render(f'Sort by {args.sort[0]}', True, yellow, background)
                        textSortRect = textSort.get_rect()
                        SortOption = {'Name': 3, 'Percent': 4}
                        textSortRect.center = (x * 1 / 3, y * SortOption[args.sort[0]] / 7)
                        display_surface.blit(textSort, textSortRect)

                    if time.time() - textAutoCheckTime < time_to_show_text:
                        textAuto = font2.render(f'Auto scrolling: {args.auto[0]}', True, yellow, background)
                        textAutoRect = textAuto.get_rect()
                        AutoOption = {'Yes': 3, 'No': 4, 'Sync': 5}
                        textAutoRect.center = (x * 1 / 3, y * AutoOption[args.auto[0]] / 7)
                        display_surface.blit(textAuto, textAutoRect)

                    if time.time() - textStockSetTime < time_to_show_text and args.equity[0] in equities:
                        textStockOverlay = font2.render(f'Now showing {args.equity[0]}', True, yellow, background)
                        textStockOverlayRect = textStockOverlay.get_rect()
                        cy = y * (equities.index(args.equity[0]) + 1) / (len(equities) + 1)
                        textStockOverlayRect.center = (x * 1 / 2, cy)
                        display_surface.blit(textStockOverlay, textStockOverlayRect)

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
                        if event.button == 1:
                            action = 6
                            prYellow("Left mouse button clicked")
                        elif event.button == 2:
                            action = 21
                            prYellow("Middle mouse button clicked")
                        elif event.button == 3:
                            action = -1
                            prYellow("Right mouse button clicked")

                    if event.type == pygame.MOUSEWHEEL:
                        if event.y < 0:
                            action = 22
                            prYellow("Wheel rolled down")
                        elif event.y > 0:
                            action = 21
                            prYellow("Wheel rolled up")

                    if event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_UP:
                            moving_y = -1
                        elif event.key == pygame.K_DOWN:
                            moving_y = 1
                        elif event.key == pygame.K_LEFT:
                            moving_x = -1
                        elif event.key == pygame.K_RIGHT:
                            moving_x = 1
                        elif event.key == pygame.K_1:
                            action = 1
                        elif event.key == pygame.K_2:
                            action = 22 if (event.mod & pygame.KMOD_LSHIFT or event.mod & pygame.KMOD_RSHIFT) else 21
                        elif event.key == pygame.K_3:
                            action = 32 if (event.mod & pygame.KMOD_LSHIFT or event.mod & pygame.KMOD_RSHIFT) else 31
                        elif event.key == pygame.K_ESCAPE:
                            action = -1

                    if event.type == pygame.QUIT:
                        prGreen("Quit event detected")
                        action = -1

                if action == 1:
                    textSortSetTime = time.time()
                    if 'Name' in args.sort:
                        args.sort = ['Percent']
                        prGreen("Now sorting by Percent")
                    else:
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
                    order = ['All', 'Stocks', 'Options', 'Both', 'Speculation', 'Others']
                    next_idx = (order.index(args.portfolio[0]) + 1) % len(order)
                    args.portfolio = [order[next_idx]]
                    prGreen(f"Now showing {args.portfolio[0]}")

                if action == 32:
                    textPortfolioSetTime = time.time()
                    order = ['All', 'Stocks', 'Options', 'Both', 'Speculation', 'Others']
                    prev_idx = (order.index(args.portfolio[0]) - 1) % len(order)
                    args.portfolio = [order[prev_idx]]
                    prGreen(f"Now showing {args.portfolio[0]}")

                if action == 21 and equities and args.equity and args.equity[0] in equities:
                    textStockSetTime = time.time()
                    last_stock_change_time = time.time()
                    index = (equities.index(args.equity[0]) + 1) % len(equities)
                    args.equity = [equities[index]]
                    prGreen(f"Now showing {args.equity[0]}")

                if action == 22 and equities and args.equity and args.equity[0] in equities:
                    textStockSetTime = time.time()
                    last_stock_change_time = time.time()
                    index = (equities.index(args.equity[0]) - 1) % len(equities)
                    args.equity = [equities[index]]
                    prGreen(f"Now showing {args.equity[0]}")

                if action == -1:
                    prGreen("Exiting program")
                    done = True
        finally:
            try:
                with lock:
                    stop_threads.value = True
            except Exception:
                pass
            p1.join(timeout=3)
            if p1.is_alive():
                p1.terminate()
            if ser is not None:
                ser.close()
            if sock is not None:
                sock.close()
            pygame.display.quit()
            pygame.quit()

