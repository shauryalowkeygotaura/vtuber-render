#pragma once
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#include <stdio.h>
__attribute__((constructor)) static void binary_stdout() { _setmode(_fileno(stdout), _O_BINARY); }
#endif
