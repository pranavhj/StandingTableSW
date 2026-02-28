import os
import glob
import time
import re

import copy


def InsertAtIndex(test_string, add_string, N):
    res = test_string[: N] + add_string + test_string[N:]
    return res


def ReadFile(fileName):
    string_inside_file = ""
    try:
        fp = open(fileName, 'r')
        string_inside_file: str = fp.read()
        # print(file_str)
        fp.close()
    except IOError:
        raise "The file not present in the specified location It is an user error"

    return string_inside_file


def WriteFile(fileName, str_to_write):
    with open(fileName, 'w+') as fp:
        fp.write(str_to_write)
        fp.close()


def findnth(string, substring, n):
    parts = string.split(substring, n + 1)
    if len(parts) <= n + 1:
        return -1
    return len(string) - len(parts[-1]) - len(substring)


def reverseFind(string, lookfor, lookFrom, nthlast):
    counter = 0
    lookFrom = min(lookFrom, len(string) - 1)
    for i in reversed(range(0, lookFrom + 2)):
        # print(string[i-len(lookfor):i],i)
        if string[i - len(lookfor):i] == lookfor:
            counter += 1
            # print("Found:",counter,i )
            if counter == nthlast:
                return i - len(lookfor)

    return -1


def findNth(ini_str, sub_str, occurance):
    # ini_str = "abababababab"
    # sub_str = "ab"
    # occurrence = 4

    # Finding nth occurrence of substring
    val1 = -1
    for i in range(0, occurance):
        val1 = ini_str.find(sub_str, val1 + 1)

    return val1


def listKeywordsPresent(str1, list1):
    for item1 in list1:
        n = str1.find(item1)
        if n != -1:
            return n
    return -1
