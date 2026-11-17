/* Stand-in for mpvpaper / swaybg in tests: ignores its arguments and waits for a signal.
 * FAKEWP_FAIL=1 makes it die right away like a wallpaper daemon that can't start. */
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

int main(void) {
    if (getenv("FAKEWP_FAIL")) {
        fprintf(stderr, "Failed to connect to the Wayland compositor\n");
        return 1;
    }
    for (;;) pause();
}
