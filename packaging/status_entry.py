import sys

from runtime import main

if __name__ == "__main__":
    sys.argv = [sys.argv[0], "--tray"]
    main()
