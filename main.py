import time
import winsound


def play_sound_1st_second():
    winsound.Beep(1000, 300)


def play_sound_12th_second():
    winsound.Beep(600, 300)


def main():
    while True:
        # Wait until the start of a new minute
        current_time = time.localtime(time.time())
        seconds_until_next_minute = 60 - current_time.tm_sec
        time.sleep(seconds_until_next_minute)

        # Play the first sound at the 1st second of the minute
        play_sound_1st_second()
        time.sleep(12)  # Wait 12 seconds before playing the next sound

        # Play the second sound at the 12th second of the minute
        play_sound_12th_second()


if __name__ == "__main__":
    main()
