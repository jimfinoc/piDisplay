#!/Users/james/Programming/piDisplay/.venv/bin/python3
import argparse
import copy
from ctypes import c_char_p
import datetime
import json
import math
from multiprocessing import Lock, Manager, Process, Value
import os
import random
import sys
import time

from dotenv import load_dotenv
import pygame
import redis.exceptions
from stockDataFunctions import RedisConnection

load_dotenv(".env")
last_three = os.getenv("last_three")

time_between_redis_pulls = 1
time_to_show_text = 2
REDIS_RETRY_INTERVAL = 5.0

textPortfolioSetTime = time.time()
textSortSetTime = time.time()
textAutoCheckTime = time.time()
textStockSetTime = time.time()

parser = argparse.ArgumentParser()
parser.add_argument("-s", "--sort", choices=['Name', 'Percent'], default=['Name'], help="Sort stocks by Name")
parser.add_argument("-p", "--portfolio", choices=['All', 'Stocks', 'Options', 'Both', 'Speculation', 'Others'], default=['Options'], help="Who's portfolio to show")
parser.add_argument("-e", "--equity", type=str, default="", help="This should be a stock (equity) symbol, if an equity is entered, the auto function will be overridden 'No'")
parser.add_argument("-a", "--auto", choices=['Yes', 'No'], default=["Yes"], help="automatically select the next stock after a few seconds of inactivity")
parser.add_argument("-r", "--refresh", default=10, help="time in seconds to advance to the next stock")
args = parser.parse_args()

if not os.path.isfile(".env"):
    print("No .env file found, please create one with your API keys")
    sys.exit(0)

if args.equity != "":
    args.auto = ['No']


def prRed(skk): print("\033[91m {}\033[00m".format(skk))
def prGreen(skk): print("\033[92m {}\033[00m".format(skk))
def prYellow(skk): print("\033[93m {}\033[00m".format(skk))
def prLightPurple(skk): print("\033[94m {}\033[00m".format(skk))
def prPurple(skk): print("\033[95m {}\033[00m".format(skk))
def prCyan(skk): print("\033[96m {}\033[00m".format(skk))
def prBlue(skk): print("\033[94m {}\033[00m".format(skk))
def prBlack(skk): print("\033[98m {}\033[00m".format(skk))


def create_redis_connection():
    """Attempt to connect to Redis and return the client, or None on failure."""
    conn = RedisConnection()
    try:
        conn.connect()
        return conn
    except redis.exceptions.RedisError as e:
        prRed(f"Redis connection failed: {e}. Retrying in {int(REDIS_RETRY_INTERVAL)}s...")
        return None


white = (255, 255, 255)
yellow = (255, 255, 0)
red = (255, 0, 0)
green = (0, 255, 0)
blue = (0, 0, 255)
cyan = (0, 255, 255)
black = (0, 0, 0)
gray = (128, 128, 128)

background = black


def set_stock_color():
    stock_color = {}
    stock_color[0] = (255 * 10 / 10, 0, 0)
    stock_color[1] = (255 * 9 / 10, 0, 0)
    stock_color[2] = (255 * 8 / 10, 0, 0)
    stock_color[3] = (255 * 7 / 10, 0, 0)
    stock_color[4] = (255 * 6 / 10, 0, 0)
    stock_color[5] = (255 * 5 / 10, 0, 0)
    stock_color[6] = (255 * 4 / 10, 0, 0)
    stock_color[7] = (255 * 3 / 10, 0, 0)
    stock_color[8] = (255 * 2 / 10, 0, 0)
    stock_color[9] = (255 * 1 / 10, 0, 0)
    stock_color[10] = black
    stock_color[11] = (0, 255 * 1 / 10, 0)
    stock_color[12] = (0, 255 * 2 / 10, 0)
    stock_color[13] = (0, 255 * 3 / 10, 0)
    stock_color[14] = (0, 255 * 4 / 10, 0)
    stock_color[15] = (0, 255 * 5 / 10, 0)
    stock_color[16] = (0, 255 * 6 / 10, 0)
    stock_color[17] = (0, 255 * 7 / 10, 0)
    stock_color[18] = (0, 255 * 8 / 10, 0)
    stock_color[19] = (0, 255 * 9 / 10, 0)
    stock_color[20] = (0, 255 * 10 / 10, 0)
    return stock_color


def set_color():
    color = {}
    color[0] = black
    color[1] = white
    color[2] = red
    color[3] = green
    color[4] = blue
    return color


def redisPullDataFunction(lock, shared_dict, stop_threads):
    worker_redis = create_redis_connection()
    local_stop = False
    start = 0.0
    retry_delay = time_between_redis_pulls

    try:
        while not local_stop:
            if time.time() - start >= retry_delay:
                with lock:
                    local_stop = stop_threads.value
                if local_stop:
                    break

                start = time.time()
                try:
                    if worker_redis is None:
                        worker_redis = create_redis_connection()
                    if worker_redis is None:
                        raise redis.exceptions.ConnectionError("Redis unavailable")

                    temp = worker_redis.return_details("My:quotes")
                    with lock:
                        shared_dict.clear()
                        if temp is not None:
                            shared_dict.update(temp)
                    retry_delay = time_between_redis_pulls
                except redis.exceptions.RedisError as e:
                    prRed(f"Worker Redis error: {e}. Retrying in {int(REDIS_RETRY_INTERVAL)} seconds...")
                    worker_redis = None
                    with lock:
                        shared_dict.clear()
                    retry_delay = REDIS_RETRY_INTERVAL

            time.sleep(0.1)
    except (BrokenPipeError, EOFError, ConnectionResetError):
        pass

    prRed('Stop printing')


class Button:
    _button_id_counter = 0
    _max_buttons = 5

    def __init__(self):
        Button._button_id_counter += 1
        self.button_id = Button._button_id_counter
        self.loading = False
        self.rect = pygame.Rect(0, 0, 0, 0)

    def load_font(self, pygame_font):
        self.font = pygame_font

    def load_text(self, pygame_text, color=red):
        self.text = self.font.render(pygame_text, True, color, None)
        self.rect = self.text.get_rect()
        self.rect.centery = surface_y * self.button_id / Button._max_buttons + 2
        self.rect.centerx = surface_x / 2

    def draw(self, surface):
        mouse_pos = pygame.mouse.get_pos()
        if self.rect.collidepoint(mouse_pos) and not self.loading:
            pygame.draw.rect(surface, white, self.rect)
        else:
            pygame.draw.rect(surface, black, self.rect)
        surface.blit(self.text, self.rect)

    def is_clicked(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                return True
        return False


quotes_button = Button()
orders_details_button = Button()
positions_details_button = Button()
stock_option_dates_button = Button()

if __name__ == '__main__':
    SerialModuleEnabled = False
    UDPacketModuleEnabled = False
    destination_ip = "127.0.0.1"
    destination_port = 12345
    try:
        import serial
        print("Serial module enabled.")
        SerialModuleEnabled = True
    except ImportError:
        print("Serial module not found. Not communicating via serial.")
    try:
        import socket
        print("UDP Socket module enabled.")
        UDPacketModuleEnabled = True
    except ImportError:
        print("Socket module not found. Not communicating via UDP.")

    print('args.sort', args.sort)
    print('args.portfolio', args.portfolio)
    print('args.equity', args.equity)
    print('args.auto', args.auto)
    print('args.refresh', args.refresh)
    print()

    myRedis = create_redis_connection()
    redis_connected = myRedis is not None
    last_redis_retry = time.time()

    pygame.init()
    pygame.display.set_caption("Option Timeline Viewer")

    with Manager() as custom_manager:
        temp_dict = custom_manager.dict()
        lock = custom_manager.Lock()

        stop_threads = Value('b', False)
        p1 = Process(target=redisPullDataFunction, args=(lock, temp_dict, stop_threads))
        p1.start()
        time.sleep(0.001)

        try:
            size = pygame.display.get_desktop_sizes()
            if size[0] == (3440, 1440):
                my_screen_size = 10
                my_screen = "Widescreen Big Monitor"
            elif size[0] == (1920, 1080):
                my_screen_size = 11
                my_screen = "Standard  Monitor"
            elif size[0] == (800, 480) or size[0] == (480, 800):
                my_screen_size = 21
                my_screen = "Pi Touchscreen 1 Monitor"
            elif size[0] == (1280, 720) or size[0] == (720, 1280):
                my_screen_size = 22
                my_screen = "Pi Touchscreen 2 Monitor"
            else:
                my_screen_size = 0
                my_screen = "an 'I'm not sure' Monitor"

            print("Looks like you are using a", my_screen)
            print("Your screen size is ", size[0])
            time.sleep(2)

            if my_screen_size == 21 or my_screen_size == 22:
                flags = pygame.FULLSCREEN
                screen_width = 0
                screen_height = 0
                pygame.mouse.set_visible(False)
            else:
                flags = pygame.SHOWN | pygame.RESIZABLE
                screen_width = 800
                screen_height = 480
                pygame.mouse.set_visible(True)

            display_surface = pygame.display.set_mode([screen_width, screen_height], flags)

            print(pygame.display.Info())
            surface_x, surface_y = display_surface.get_size()

            print('surface_x')
            print(surface_x)
            print('surface_y')
            print(surface_y)

            color = set_color()
            stock_color = set_stock_color()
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
            change = 0
            change_percent = 0
            largestDate = 0
            startingSmallFont = 15
            smallFont = startingSmallFont
            largeFont = 30
            current_year = 0
            last_year = 0
            years = []
            all_option_dates = []
            auto_refresh_time = time.time()
            lastDisplayStock = ""

            while not done:
                clock.tick(30)
                mouse_pos = pygame.mouse.get_pos()
                today = datetime.date.today()
                current_year = today.year
                years = [current_year]
                equities = []
                redisFilterData = {}

                with lock:
                    redisMyQuotes = copy.deepcopy(dict(temp_dict))

                if not redis_connected and (time.time() - last_redis_retry >= REDIS_RETRY_INTERVAL):
                    last_redis_retry = time.time()
                    myRedis = create_redis_connection()
                    if myRedis is not None:
                        redis_connected = True
                        prGreen("Reconnected to Redis!")

                position_details = None
                all_stock_option_dates = None
                list_of_symbol_open_orders = []

                if redis_connected and myRedis is not None:
                    try:
                        try:
                            My_open_orders = myRedis.return_orders("open") or []
                        except redis.exceptions.RedisError:
                            raise
                        except Exception:
                            My_open_orders = []

                        for each in My_open_orders:
                            for each_leg in each.get("orderLegCollection", []):
                                if each_leg.get("orderLegType") == "OPTION":
                                    list_of_symbol_open_orders.append(each_leg["instrument"]["symbol"])

                        try:
                            if 'All' in args.portfolio:
                                for each in redisMyQuotes:
                                    redisFilterData[each] = redisMyQuotes[each]
                                    equities.append(each)
                            elif 'Stocks' in args.portfolio:
                                for each in (myRedis.return_positions("stock") or []):
                                    if each in redisMyQuotes:
                                        redisFilterData[each] = redisMyQuotes[each]
                                        equities.append(each)
                            elif 'Options' in args.portfolio:
                                for each in (myRedis.return_positions("option") or []):
                                    if each in redisMyQuotes:
                                        redisFilterData[each] = redisMyQuotes[each]
                                        equities.append(each)
                            elif 'Both' in args.portfolio:
                                for each in (myRedis.return_positions("stock") or []):
                                    if each in redisMyQuotes:
                                        redisFilterData[each] = redisMyQuotes[each]
                                        equities.append(each)
                                for each in (myRedis.return_positions("option") or []):
                                    if each in redisMyQuotes:
                                        redisFilterData[each] = redisMyQuotes[each]
                                        equities.append(each)
                            elif 'Speculation' in args.portfolio:
                                for each in (myRedis.return_details("My_speculation_stocks") or []):
                                    if each in redisMyQuotes:
                                        redisFilterData[each] = redisMyQuotes[each]
                                        equities.append(each)
                            elif 'Others' in args.portfolio:
                                for each in (myRedis.return_details("My_other_stocks") or []):
                                    if each in redisMyQuotes:
                                        redisFilterData[each] = redisMyQuotes[each]
                                        equities.append(each)
                        except redis.exceptions.RedisError:
                            raise
                        except TypeError:
                            pass

                        position_details = myRedis.return_details(f"My:{last_three}:positions_details")
                        all_stock_option_dates = myRedis.return_details("All:stock_option_dates")

                    except redis.exceptions.RedisError as e:
                        prRed(f"Main loop Redis error: {e}. Retrying in {int(REDIS_RETRY_INTERVAL)}s...")
                        redis_connected = False
                        myRedis = None
                        last_redis_retry = time.time()

                temp = sorted(set(equities))
                if not redisMyQuotes:
                    equities = list()
                else:
                    equities = list(temp)

                if equities and not args.equity:
                    args.equity = [equities[0]]
                elif not equities:
                    args.equity = []

                if equities and args.equity:
                    displayStock = args.equity[0]
                else:
                    displayStock = ""

                if SerialModuleEnabled:
                    if lastDisplayStock != displayStock:
                        try:
                            ser = serial.Serial('/dev/ttyS0', 9600, timeout=1)
                            ser.write(f'{displayStock}\n'.encode())
                            ser.close()
                            lastDisplayStock = displayStock
                        except serial.SerialException as e:
                            prRed(f"Serial communication error: {e}")
                elif UDPacketModuleEnabled:
                    if lastDisplayStock != displayStock:
                        try:
                            data_to_send = f'{displayStock}\n'.encode()
                            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                            sock.sendto(data_to_send, (destination_ip, destination_port))
                            sock.close()
                            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                            sock.sendto(data_to_send, (destination_ip, destination_port + 1))
                            sock.close()
                            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                            sock.sendto(data_to_send, (destination_ip, destination_port + 2))
                            sock.close()
                            lastDisplayStock = displayStock
                        except socket.error as e:
                            prRed(f"UDP communication error: {e}")

                if not redisMyQuotes:
                    highPrice = 0
                    lowPrice = 0
                    stock_52_week_high = 0
                    stock_52_week_low = 0
                    currentPrice = 0
                    largestDate = 0
                else:
                    if displayStock in redisMyQuotes:
                        highPrice = redisMyQuotes[displayStock]['52_week_high']
                        lowPrice = redisMyQuotes[displayStock]['52_week_low']
                        stock_52_week_high = redisMyQuotes[displayStock]['52_week_high']
                        stock_52_week_low = redisMyQuotes[displayStock]['52_week_low']
                        currentPrice = redisMyQuotes[displayStock]['price']
                        change = redisMyQuotes[displayStock]['change']
                        change_percent = redisMyQuotes[displayStock]['change_percent']
                        largestDate = 0

                if position_details and isinstance(position_details, dict) and "securitiesAccount" in position_details:
                    for each in position_details["securitiesAccount"].get("positions", []):
                        if each["instrument"]["assetType"] == "OPTION":
                            if each["instrument"]["underlyingSymbol"] == displayStock:
                                optionSymbol = each["instrument"]["symbol"]
                                strike = float(optionSymbol[13:21]) / 1000
                                highPrice = max(highPrice, strike)
                                lowPrice = min(lowPrice, strike)
                                expirationDate = optionSymbol[6:12]
                                largestDate = str(max(int(largestDate), int(expirationDate)))
                                last_year = max(last_year, int(f'20{expirationDate[0:2]}'))
                                years.append(int(f'20{expirationDate[0:2]}'))
                                years = sorted(list(set(years)))

                try:
                    if all_stock_option_dates and displayStock in all_stock_option_dates:
                        all_option_dates = all_stock_option_dates[displayStock]
                    else:
                        all_option_dates = []
                except Exception:
                    all_option_dates = []

                my_rect = {}
                count = 0
                stockList = []
                for each in redisFilterData:
                    stockList.append(redisFilterData[each])

                leftside = int(50 * surface_x / 800)
                rightside = int(730 * surface_x / 800)
                topside = 20
                bottomside = surface_y - 40

                pygame.draw.rect(display_surface, background, (0, 0, surface_x, surface_y), width=0)
                pygame.draw.rect(display_surface, (100, 100, 0), (leftside, 20, rightside, surface_y - 20 - 40), width=2)

                test_x += moving_x
                test_y += moving_y

                font = pygame.font.Font('freesansbold.ttf', 15)
                textProgram = font.render("Option Timeline", True, white, background)
                textProgramRect = textProgram.get_rect()
                textProgramRect.centery = 10 / 480 * surface_y
                textProgramRect.centerx = 400 / 800 * surface_x
                display_surface.blit(textProgram, textProgramRect)

                now = datetime.datetime.now()
                current_time_str = now.strftime("%Y-%m-%d %H:%M:%S")
                textTime = font.render(f"{current_time_str}", True, white, background)
                textTimeRect = textTime.get_rect()
                textTimeRect.centery = 10 / 480 * surface_y
                textTimeRect.right = surface_x - 5
                display_surface.blit(textTime, textTimeRect)

                if displayStock:
                    font = pygame.font.Font('freesansbold.ttf', smallFont)
                    textStock = font.render(f"{displayStock}", True, yellow, background)
                    textStockRect = textStock.get_rect()
                    textStockRect.centery = 10 / 480 * surface_y
                    textStockRect.left = 5
                    display_surface.blit(textStock, textStockRect)
                    current_price_string = f"{currentPrice:.2f}"
                    if change > 0:
                        textPriceCur = font.render(current_price_string, True, green, background)
                    elif change < 0:
                        textPriceCur = font.render(current_price_string, True, red, background)
                    else:
                        textPriceCur = font.render(current_price_string, True, gray, background)
                    textPriceCurRect = textPriceCur.get_rect()
                    textPriceCurRect.centery = textStockRect.centery
                    textPriceCurRect.left = textStockRect.right + 5
                    display_surface.blit(textPriceCur, textPriceCurRect)

                    change_percent_string = f"{change_percent:.2f}%"
                    if change > 0:
                        textChangePercent = font.render(change_percent_string, True, green, background)
                    elif change < 0:
                        textChangePercent = font.render(change_percent_string, True, red, background)
                    else:
                        textChangePercent = font.render(change_percent_string, True, gray, background)

                    textChangePercentRect = textChangePercent.get_rect()
                    textChangePercentRect.centery = textStockRect.centery
                    textChangePercentRect.left = textPriceCurRect.right + 5
                    display_surface.blit(textChangePercent, textChangePercentRect)

                    if change > 0:
                        textChange = font.render(f"{change}", True, green, background)
                    elif change < 0:
                        textChange = font.render(f"{change}", True, red, background)
                    else:
                        textChange = font.render(f"{change}", True, gray, background)
                    textChangeRect = textChange.get_rect()
                    textChangeRect.centery = textStockRect.centery
                    textChangeRect.left = textChangePercentRect.right + 5
                    display_surface.blit(textChange, textChangeRect)

                if displayStock and highPrice != lowPrice:
                    textPriceHigh = font.render(f"{highPrice:.2f}", True, white, background)
                    textPriceHighRect = textPriceHigh.get_rect()
                    textPriceHighRect.centery = 35 / 480 * surface_y
                    textPriceHighRect.left = 5
                    display_surface.blit(textPriceHigh, textPriceHighRect)

                    textPriceLow = font.render(f"{lowPrice:.2f}", True, white, background)
                    textPriceLowRect = textPriceLow.get_rect()
                    textPriceLowRect.centery = 425 / 480 * surface_y
                    textPriceLowRect.left = 5
                    display_surface.blit(textPriceLow, textPriceLowRect)

                    textPrice52High = font.render(f"{stock_52_week_high:.2f}", True, cyan, background)
                    textPrice52HighRect = textPrice52High.get_rect()
                    textPrice52HighRect.centery = textPriceLowRect.centery + (stock_52_week_high - lowPrice) * (textPriceHighRect.centery - textPriceLowRect.centery) / (highPrice - lowPrice)
                    textPrice52HighRect.left = 5
                    display_surface.blit(textPrice52High, textPrice52HighRect)
                    leftside = int(50 * surface_x / 800)
                    rightside = int(778 * surface_x / 800)
                    dash_length, space_length = 5, 5
                    for xskip in range(leftside + 1, rightside - 1, dash_length + space_length):
                        dash_end_x = min(xskip + dash_length, rightside - 1)
                        pygame.draw.line(display_surface, cyan, (xskip, textPrice52HighRect.centery), (dash_end_x, textPrice52HighRect.centery), 1)

                    textPrice52Low = font.render(f"{stock_52_week_low:.2f}", True, cyan, background)
                    textPrice52LowRect = textPrice52Low.get_rect()
                    textPrice52LowRect.centery = textPriceLowRect.centery + (stock_52_week_low - lowPrice) * (textPriceHighRect.centery - textPriceLowRect.centery) / (highPrice - lowPrice)
                    textPrice52LowRect.left = 5
                    display_surface.blit(textPrice52Low, textPrice52LowRect)
                    dash_length, space_length = 5, 5
                    for xskip in range(leftside + 1, rightside - 1, dash_length + space_length):
                        dash_end_x = min(xskip + dash_length, rightside - 1)
                        pygame.draw.line(display_surface, cyan, (xskip, textPrice52LowRect.centery), (dash_end_x, textPrice52LowRect.centery), 1)

                    if change > 0:
                        textPriceCur = font.render(f"{currentPrice:.2f}", True, green, background)
                    elif change < 0:
                        textPriceCur = font.render(f"{currentPrice:.2f}", True, red, background)
                    else:
                        textPriceCur = font.render(f"{currentPrice:.2f}", True, gray, background)
                    textPriceCurRect = textPriceCur.get_rect()
                    textPriceCurRect.centery = textPriceLowRect.centery + (currentPrice - lowPrice) * (textPriceHighRect.centery - textPriceLowRect.centery) / (highPrice - lowPrice)
                    textPriceCurRect.left = 5
                    display_surface.blit(textPriceCur, textPriceCurRect)
                    dash_length, space_length = 10, 10
                    for xskip in range(leftside + 1, rightside - 1, dash_length + space_length):
                        dash_end_x = min(xskip + dash_length, rightside - 1)
                        pygame.draw.line(display_surface, yellow, (xskip, textPriceCurRect.centery), (dash_end_x, textPriceCurRect.centery), 1)
                    circleSize = 5
                    circleColor = yellow
                    circlex = 51
                    pygame.draw.circle(display_surface, circleColor, (circlex, textPriceCurRect.centery), circleSize)

                    dictionary_for_dates_and_x_coordinates = {}
                    today = datetime.date.today()
                    current_month = today.month
                    current_day = today.day
                    current_year = today.year
                    textDate1 = font.render(f"{current_month}/{current_day}", True, yellow, background)
                    textDateRect1 = textDate1.get_rect()
                    textDateRect1.center = (50 / 800 * surface_x, 450 / 480 * surface_y)
                    display_surface.blit(textDate1, textDateRect1)

                    dictionary_for_dates_and_x_coordinates[f'{today.year}-{today.month:02d}-{today.day:02d}'] = textDateRect1.centerx

                    last_year_to_check = current_year
                    current_year_x_coordinate = textDateRect1.centerx

                    today_dt = datetime.datetime.today()
                    last_date = today_dt
                    for each in all_option_dates:
                        each_datetime = datetime.datetime.strptime(each, '%Y-%m-%d')
                        if each_datetime >= last_date:
                            last_date = each_datetime
                        years.append(each_datetime.year)

                    last_month = last_date.month
                    last_day = last_date.day
                    last_year = last_date.year
                    textDateN = font.render(f"{last_month}/{last_day}", True, white, background)
                    textDateRectN = textDateN.get_rect()
                    textDateRectN.center = (780 / 800 * surface_x, 450 / 480 * surface_y)
                    display_surface.blit(textDateN, textDateRectN)

                    dictionary_for_dates_and_x_coordinates[f'{last_year}-{last_month:02d}-{last_day:02d}'] = textDateRectN.centerx

                    all_dates = copy.deepcopy(all_option_dates)
                    all_dates.insert(0, f'{today_dt.year}-{today_dt.month:02d}-{today_dt.day:02d}')
                    all_dates = sorted(list(set(all_dates)))

                    for each in all_dates:
                        each_datetime = datetime.datetime.strptime(each, '%Y-%m-%d')
                        each_month = each_datetime.month
                        each_day = each_datetime.day
                        each_year = each_datetime.year
                        if f'{each_year}-{each_month:02d}-{each_day:02d}' not in dictionary_for_dates_and_x_coordinates:
                            dictionary_for_dates_and_x_coordinates[f'{each_year}-{each_month:02d}-{each_day:02d}'] = 0

                    if len(dictionary_for_dates_and_x_coordinates) > 1:
                        for each in all_dates[1:-1]:
                            each_datetime = datetime.datetime.strptime(each, '%Y-%m-%d')
                            each_month = each_datetime.month
                            each_day = each_datetime.day
                            each_year = each_datetime.year

                            text1 = font.render(f"{each_month}/{each_day}", True, white, background)
                            textRect1 = text1.get_rect()
                            textRect1.centery = textDateRect1.centery
                            textRect1.centerx = 50 / 800 * surface_x + (all_dates.index(each)) * (textDateRectN.centerx - textDateRect1.centerx) / (len(dictionary_for_dates_and_x_coordinates) - 1)
                            display_surface.blit(text1, textRect1)

                            if each_year != last_year_to_check:
                                last_year_to_check = each_year
                                averagex = (current_year_x_coordinate + textRect1.centerx) / 2
                                pygame.draw.line(display_surface, (64, 64, 64), (averagex, 20), (averagex, surface_y - 20), 1)
                            else:
                                current_year_x_coordinate = textRect1.centerx

                    if position_details and isinstance(position_details, dict) and "securitiesAccount" in position_details and len(all_dates) > 1:
                        for each in position_details["securitiesAccount"].get("positions", []):
                            if each["instrument"]["assetType"] == "OPTION":
                                try:
                                    if each["instrument"]["underlyingSymbol"] == displayStock:
                                        optionSymbol = each["instrument"]["symbol"]
                                        typeOption = optionSymbol[12:13]
                                        strike = float(optionSymbol[13:21]) / 1000
                                        tempDate = optionSymbol[6:12]
                                        expirationDateTime = datetime.datetime.strptime(f'20{tempDate}', '%Y%m%d')
                                        expirationDate = expirationDateTime.strftime('%Y-%m-%d')

                                        circlex = 50 / 800 * surface_x + (all_dates.index(expirationDate)) * (textDateRectN.centerx - textDateRect1.centerx) / (len(all_dates) - 1)
                                        circley = textPriceLowRect.centery + (strike - lowPrice) * (textPriceHighRect.centery - textPriceLowRect.centery) / (highPrice - lowPrice)
                                        if optionSymbol in list_of_symbol_open_orders:
                                            circleColor = yellow
                                            pygame.draw.circle(display_surface, circleColor, (circlex, circley), 6)
                                            circleSize = 4
                                        else:
                                            circleSize = 5
                                        if typeOption == 'C':
                                            circleColor = green
                                        elif typeOption == 'P':
                                            circleColor = red
                                        circle_rect = pygame.draw.circle(display_surface, circleColor, (circlex, circley), circleSize)
                                        if circle_rect.collidepoint(mouse_pos):
                                            pygame.draw.line(display_surface, blue, (leftside + 1, circley), (circlex, circley), 1)

                                            blue_price_text = font.render(f"{strike:.2f}", True, blue, white)
                                            blue_price_textRect = blue_price_text.get_rect()
                                            blue_price_textRect.centery = circley
                                            blue_price_textRect.left = textPriceHighRect.left
                                            display_surface.blit(blue_price_text, blue_price_textRect)

                                            pygame.draw.line(display_surface, blue, (circlex, bottomside - 1), (circlex, circley), 1)

                                            blue_date_text = font.render(f"{expirationDateTime.month}/{expirationDateTime.day}", True, blue, white)
                                            blue_date_textRect = blue_date_text.get_rect()
                                            blue_date_textRect.centerx = circlex
                                            blue_date_textRect.centery = textDateRect1.centery
                                            display_surface.blit(blue_date_text, blue_date_textRect)

                                        pygame.draw.circle(display_surface, circleColor, (circlex, circley), circleSize)

                                        if each["shortQuantity"] > 1:
                                            qty_font = pygame.font.Font('freesansbold.ttf', 12)
                                            textLong = qty_font.render(f"x{int(each['shortQuantity'])}", True, circleColor, background)
                                            textLongRect = textLong.get_rect()
                                            textLongRect.center = (circlex + 10, circley - 12)
                                            display_surface.blit(textLong, textLongRect)
                                except Exception:
                                    pass

                font2 = pygame.font.Font('freesansbold.ttf', 30)
                if time.time() - textPortfolioSetTime < time_to_show_text:
                    textPortfolio = font2.render(f'Portfolio shown is {args.portfolio[0]}', True, yellow, background)
                    textPortfolioRect = textPortfolio.get_rect()
                    surface_x, surface_y = display_surface.get_size()
                    cx = surface_x * 2 / 3
                    PortfolioOption = {'All': 1, 'Stocks': 2, 'Options': 3, 'Both': 4, 'Speculation': 5, 'Others': 6}
                    cy = surface_y * PortfolioOption[args.portfolio[0]] / 7
                    textPortfolioRect.center = (cx, cy)
                    display_surface.blit(textPortfolio, textPortfolioRect)

                if time.time() - textSortSetTime < time_to_show_text:
                    textSort = font2.render(f'Sort by {args.sort[0]}', True, yellow, background)
                    textSortRect = textSort.get_rect()
                    surface_x, surface_y = display_surface.get_size()
                    cx = surface_x * 1 / 3
                    SortOption = {'Name': 3, 'Percent': 4}
                    cy = surface_y * SortOption[args.sort[0]] / 7
                    textSortRect.center = (cx, cy)
                    display_surface.blit(textSort, textSortRect)

                if time.time() - textAutoCheckTime < time_to_show_text:
                    textSort = font2.render(f'Auto scrolling: {args.auto[0]}', True, yellow, background)
                    textSortRect = textSort.get_rect()
                    surface_x, surface_y = display_surface.get_size()
                    cx = surface_x * 1 / 3
                    SortOption = {'Yes': 3, 'No': 4}
                    cy = surface_y * SortOption[args.auto[0]] / 7
                    textSortRect.center = (cx, cy)
                    display_surface.blit(textSort, textSortRect)

                if time.time() - textStockSetTime < time_to_show_text:
                    textSort = font2.render(f'Now showing {displayStock}', True, yellow, background)
                    textSortRect = textSort.get_rect()
                    surface_x, surface_y = display_surface.get_size()
                    cx = surface_x * 1 / 2
                    if len(equities) != 0 and displayStock in equities:
                        cy = surface_y * (equities.index(displayStock) + 1) / (len(equities) + 1)
                    else:
                        cy = surface_y / 2
                    textSortRect.center = (cx, cy)
                    if not SerialModuleEnabled:
                        pygame.image.save(display_surface, f".stock_{displayStock}.png")
                    if len(equities) != 0:
                        display_surface.blit(textSort, textSortRect)

                if not redis_connected or myRedis is None:
                    seconds_left = max(0, int(math.ceil(REDIS_RETRY_INTERVAL - (time.time() - last_redis_retry))))
                    err_text = font2.render(f"Database unreachable - retrying in {seconds_left}s...", True, red, background)
                    err_rect = err_text.get_rect(center=(surface_x / 2, surface_y / 2))
                    display_surface.blit(err_text, err_rect)
                else:
                    try:
                        if not myRedis.exists("My:quotes"):
                            quotes_button.load_font(font2)
                            if myRedis.exists("Requested:quotes"):
                                quotes_button.load_text("Requested My:quotes.", yellow)
                            else:
                                quotes_button.load_text("Please load My:quotes into Redis.")
                            quotes_button.draw(display_surface)

                        if not myRedis.exists("My:orders_details"):
                            orders_details_button.load_font(font2)
                            if myRedis.exists("Requested:orders_details"):
                                orders_details_button.load_text("Requested My:orders_details.", yellow)
                            else:
                                orders_details_button.load_text("Please load My:orders_details into Redis.")
                            orders_details_button.draw(display_surface)

                        if not myRedis.exists(f"My:{last_three}:positions_details"):
                            positions_details_button.load_font(font2)
                            if myRedis.exists("Requested:positions_details"):
                                positions_details_button.load_text(f"Requested My:{last_three}:positions_details.", yellow)
                            else:
                                positions_details_button.load_text(f"Please load My:{last_three}:positions_details into Redis.")
                            positions_details_button.draw(display_surface)

                        if not myRedis.exists("All:stock_option_dates"):
                            stock_option_dates_button.load_font(font2)
                            if myRedis.exists("Requested:stock_option_dates"):
                                stock_option_dates_button.load_text("Requested All:stock_option_dates.", yellow)
                            else:
                                stock_option_dates_button.load_text("Please load All:stock_option_dates into Redis.")
                            stock_option_dates_button.draw(display_surface)
                    except redis.exceptions.RedisError as e:
                        prRed(f"Redis check error: {e}. Retrying in {int(REDIS_RETRY_INTERVAL)}s...")
                        redis_connected = False
                        myRedis = None
                        last_redis_retry = time.time()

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
                        if redis_connected and myRedis is not None and (
                            quotes_button.is_clicked(event)
                            or orders_details_button.is_clicked(event)
                            or positions_details_button.is_clicked(event)
                            or stock_option_dates_button.is_clicked(event)
                        ):
                            try:
                                if quotes_button.is_clicked(event):
                                    print("quotes_button clicked")
                                    myRedis.set("Requested:quotes", "True")
                                elif orders_details_button.is_clicked(event):
                                    print("orders_details_button clicked")
                                    myRedis.set("Requested:orders_details", "True")
                                elif positions_details_button.is_clicked(event):
                                    print("positions_details_button clicked")
                                    myRedis.set("Requested:positions_details", "True")
                                elif stock_option_dates_button.is_clicked(event):
                                    print("stock_option_dates_button clicked")
                                    myRedis.set("Requested:stock_option_dates", "True")
                            except redis.exceptions.RedisError as e:
                                prRed(f"Redis write error: {e}")
                                redis_connected = False
                                myRedis = None
                                last_redis_retry = time.time()
                        else:
                            if pygame.mouse.get_pressed()[0]:
                                action = 5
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
                            prYellow("Wheel rolled up")
                        if event.y > 0:
                            action = 21
                            prYellow("Wheel rolled down")
                    if event.type == pygame.KEYDOWN:
                        if event.key == pygame.K_UP:
                            action = 22
                            prYellow("Up key pressed")
                        if event.key == pygame.K_DOWN:
                            action = 21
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
                        if event.key == pygame.K_a or event.key == pygame.K_SCROLLOCK or event.key == pygame.K_SCROLLLOCK:
                            action = 5
                            prYellow("a key pressed")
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
                        if event.key == pygame.K_EQUALS or event.key == pygame.K_KP_EQUALS:
                            action = 40
                            prYellow("= key pressed")
                        if event.key == pygame.K_MINUS or event.key == pygame.K_KP_MINUS:
                            if event.mod & pygame.KMOD_LSHIFT or event.mod & pygame.KMOD_RSHIFT:
                                action = 41
                                prYellow("shift - key pressed")
                            else:
                                action = 42
                                prYellow("- key pressed")
                        if event.key == pygame.K_PLUS or event.key == pygame.K_KP_PLUS:
                            if event.mod & pygame.KMOD_LSHIFT or event.mod & pygame.KMOD_RSHIFT:
                                action = 42
                                prYellow("shift + key pressed")
                            else:
                                action = 41
                                prYellow("+ key pressed")
                        if event.key == pygame.K_ESCAPE:
                            action = -1
                            prYellow("Escape key pressed")
                    if event.type == pygame.QUIT:
                        prGreen("Quit event detected")
                        action = -1

                if 'Yes' in args.auto:
                    if action == 0:
                        if time.time() - auto_refresh_time > args.refresh:
                            action = 21
                            auto_refresh_time = time.time()
                    else:
                        auto_refresh_time = time.time()

                try:
                    if action == 1:
                        textSortSetTime = time.time()
                        if 'Name' in args.sort:
                            args.sort = ['Percent']
                            prGreen("Now sorting by Percent")
                        elif 'Percent' in args.sort:
                            args.sort = ['Name']
                            prGreen("Now sorting by Name")

                    if action == 5:
                        textAutoCheckTime = time.time()
                        if 'No' in args.auto:
                            args.auto = ['Yes']
                            prRed("Now auto scrolling")
                        elif 'Yes' in args.auto:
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

                    if action == 21 and equities:
                        textStockSetTime = time.time()
                        index = equities.index(args.equity[0])
                        if index == len(equities) - 1:
                            index = 0
                        else:
                            index = index + 1
                        args.equity = [equities[index]]
                        prGreen(f"Now showing {args.equity[0]}")

                    if action == 22 and equities:
                        textStockSetTime = time.time()
                        index = equities.index(args.equity[0])
                        if index == 0:
                            index = len(equities) - 1
                        else:
                            index = index - 1
                        args.equity = [equities[index]]
                        prGreen(f"Now showing {args.equity[0]}")

                    if action == -1:
                        prGreen("Exiting program")
                        done = True

                    if action == 40:
                        smallFont = startingSmallFont

                    if action == 41:
                        smallFont = smallFont + 1
                        if smallFont > largeFont:
                            smallFont = largeFont

                    if action == 42:
                        smallFont = smallFont - 1
                        if smallFont < 5:
                            smallFont = 5

                except Exception:
                    time.sleep(1)
        finally:
            try:
                with lock:
                    stop_threads.value = True
            except Exception:
                pass
            if p1.is_alive():
                p1.join(timeout=2.0)
                if p1.is_alive():
                    p1.terminate()
            pygame.display.quit()
            pygame.quit()

