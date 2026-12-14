-- Phase 10.1 database preparation
-- ALTER TABLE statements

ALTER TABLE mind_game_attempts
    ADD COLUMN problem_id INT NULL AFTER match_id;

ALTER TABLE mind_game_attempts
    MODIFY COLUMN selected_option_id INT NULL;

ALTER TABLE mind_game_attempts
    ADD CONSTRAINT fk_mind_game_attempt_problem
    FOREIGN KEY (problem_id) REFERENCES problems(id);

ALTER TABLE mind_game_attempts
    ADD CONSTRAINT uq_mind_game_attempt_user_problem
    UNIQUE (user_id, problem_id);


-- Scenario questions for the first five levels.
-- INSERT statements preserve existing mind games.
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l
JOIN (
    SELECT 1 AS level_number, 'A user registration form stores a person''s age. Which Python type is usually the best choice?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 1, 'A shopping app stores whether an order is paid. Which value type should represent only paid or not paid?', 'Logic'
    UNION ALL SELECT 1, 'What is the correct variable name for storing a student''s full name in Python?', 'Logic'
    UNION ALL SELECT 2, 'A shop gives a 10 percent discount. Which expression calculates the final price from price?', 'Math'
    UNION ALL SELECT 2, 'What is the output of 17 // 5 in Python?', 'Output Prediction'
    UNION ALL SELECT 2, 'A user has 12 points and needs at least 10. Which comparison is true?', 'Logic'
    UNION ALL SELECT 3, 'A login system accepts a password only when it is at least 8 characters. Which condition is appropriate?', 'Logic'
    UNION ALL SELECT 3, 'A temperature is 35 degrees. Which condition identifies a hot day?', 'Logic'
    UNION ALL SELECT 3, 'A number is 12. Which condition checks whether it is even?', 'Logic'
    UNION ALL SELECT 4, 'A function must print every student name stored in a list. Which loop is appropriate?', 'Logic'
    UNION ALL SELECT 4, 'What does range(1, 6) produce in Python?', 'Output Prediction'
    UNION ALL SELECT 4, 'A program adds ten numbers. Which loop repeats exactly ten times?', 'Logic'
    UNION ALL SELECT 5, 'A program must find the remainder when 29 is divided by 5. Which operator gives the remainder?', 'Math'
    UNION ALL SELECT 5, 'A number 28 is checked for divisibility by 4. Which result is correct?', 'Logic'
    UNION ALL SELECT 5, 'An ATM needs to check whether an account balance is enough for a 200 rupee withdrawal. Which condition is correct?', 'Logic'
) q ON q.level_number = l.level_number
WHERE NOT EXISTS (
    SELECT 1 FROM mind_games mg
    WHERE mg.level_id = l.id AND mg.question = q.question
);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id, o.option_text, o.is_correct
FROM mind_games mg
JOIN levels l ON l.id = mg.level_id
JOIN (
    SELECT 'A user registration form stores a person''s age. Which Python type is usually the best choice?' AS question, 'An integer' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'A user registration form stores a person''s age. Which Python type is usually the best choice?', 'A boolean', 0
    UNION ALL SELECT 'A user registration form stores a person''s age. Which Python type is usually the best choice?', 'A list', 0
    UNION ALL SELECT 'A user registration form stores a person''s age. Which Python type is usually the best choice?', 'A dictionary', 0
    UNION ALL SELECT 'A shopping app stores whether an order is paid. Which value type should represent only paid or not paid?', 'Boolean', 1
    UNION ALL SELECT 'A shopping app stores whether an order is paid. Which value type should represent only paid or not paid?', 'Integer', 0
    UNION ALL SELECT 'A shopping app stores whether an order is paid. Which value type should represent only paid or not paid?', 'String only', 0
    UNION ALL SELECT 'A shopping app stores whether an order is paid. Which value type should represent only paid or not paid?', 'List', 0
    UNION ALL SELECT 'What is the correct variable name for storing a student''s full name in Python?', 'full_name', 1
    UNION ALL SELECT 'What is the correct variable name for storing a student''s full name in Python?', '2name', 0
    UNION ALL SELECT 'What is the correct variable name for storing a student''s full name in Python?', 'full name', 0
    UNION ALL SELECT 'What is the correct variable name for storing a student''s full name in Python?', 'class', 0
    UNION ALL SELECT 'A shop gives a 10 percent discount. Which expression calculates the final price from price?', 'price * 0.90', 1
    UNION ALL SELECT 'A shop gives a 10 percent discount. Which expression calculates the final price from price?', 'price * 0.10', 0
    UNION ALL SELECT 'A shop gives a 10 percent discount. Which expression calculates the final price from price?', 'price + 10', 0
    UNION ALL SELECT 'A shop gives a 10 percent discount. Which expression calculates the final price from price?', 'price - 10', 0
    UNION ALL SELECT 'What is the output of 17 // 5 in Python?', '3', 1
    UNION ALL SELECT 'What is the output of 17 // 5 in Python?', '3.4', 0
    UNION ALL SELECT 'What is the output of 17 // 5 in Python?', '2', 0
    UNION ALL SELECT 'What is the output of 17 // 5 in Python?', '4', 0
    UNION ALL SELECT 'A user has 12 points and needs at least 10. Which comparison is true?', '12 >= 10', 1
    UNION ALL SELECT 'A user has 12 points and needs at least 10. Which comparison is true?', '12 < 10', 0
    UNION ALL SELECT 'A user has 12 points and needs at least 10. Which comparison is true?', '12 == 10', 0
    UNION ALL SELECT 'A user has 12 points and needs at least 10. Which comparison is true?', '10 > 12', 0
    UNION ALL SELECT 'A login system accepts a password only when it is at least 8 characters. Which condition is appropriate?', 'len(password) >= 8', 1
    UNION ALL SELECT 'A login system accepts a password only when it is at least 8 characters. Which condition is appropriate?', 'len(password) = 8', 0
    UNION ALL SELECT 'A login system accepts a password only when it is at least 8 characters. Which condition is appropriate?', 'len(password) < 8', 0
    UNION ALL SELECT 'A login system accepts a password only when it is at least 8 characters. Which condition is appropriate?', 'password == 8', 0
    UNION ALL SELECT 'A temperature is 35 degrees. Which condition identifies a hot day?', 'temperature >= 30', 1
    UNION ALL SELECT 'A temperature is 35 degrees. Which condition identifies a hot day?', 'temperature < 30', 0
    UNION ALL SELECT 'A temperature is 35 degrees. Which condition identifies a hot day?', 'temperature == 30', 0
    UNION ALL SELECT 'A temperature is 35 degrees. Which condition identifies a hot day?', 'temperature != 30', 0
    UNION ALL SELECT 'A number is 12. Which condition checks whether it is even?', 'number % 2 == 0', 1
    UNION ALL SELECT 'A number is 12. Which condition checks whether it is even?', 'number / 2 == 0', 0
    UNION ALL SELECT 'A number is 12. Which condition checks whether it is even?', 'number % 2 == 1', 0
    UNION ALL SELECT 'A number is 12. Which condition checks whether it is even?', 'number > 2', 0
    UNION ALL SELECT 'A function must print every student name stored in a list. Which loop is appropriate?', 'for name in students', 1
    UNION ALL SELECT 'A function must print every student name stored in a list. Which loop is appropriate?', 'if name in students', 0
    UNION ALL SELECT 'A function must print every student name stored in a list. Which loop is appropriate?', 'print students once', 0
    UNION ALL SELECT 'A function must print every student name stored in a list. Which loop is appropriate?', 'break before every name', 0
    UNION ALL SELECT 'What does range(1, 6) produce in Python?', '1, 2, 3, 4, 5', 1
    UNION ALL SELECT 'What does range(1, 6) produce in Python?', '1, 2, 3, 4, 5, 6', 0
    UNION ALL SELECT 'What does range(1, 6) produce in Python?', '0, 1, 2, 3, 4, 5', 0
    UNION ALL SELECT 'What does range(1, 6) produce in Python?', '1, 3, 5', 0
    UNION ALL SELECT 'A program adds ten numbers. Which loop repeats exactly ten times?', 'for i in range(10)', 1
    UNION ALL SELECT 'A program adds ten numbers. Which loop repeats exactly ten times?', 'for i in range(11)', 0
    UNION ALL SELECT 'A program adds ten numbers. Which loop repeats exactly ten times?', 'while i', 0
    UNION ALL SELECT 'A program adds ten numbers. Which loop repeats exactly ten times?', 'if i in range(10)', 0
    UNION ALL SELECT 'A program must find the remainder when 29 is divided by 5. Which operator gives the remainder?', '%', 1
    UNION ALL SELECT 'A program must find the remainder when 29 is divided by 5. Which operator gives the remainder?', '/', 0
    UNION ALL SELECT 'A program must find the remainder when 29 is divided by 5. Which operator gives the remainder?', '//', 0
    UNION ALL SELECT 'A program must find the remainder when 29 is divided by 5. Which operator gives the remainder?', '**', 0
    UNION ALL SELECT 'A number 28 is checked for divisibility by 4. Which result is correct?', '28 % 4 == 0', 1
    UNION ALL SELECT 'A number 28 is checked for divisibility by 4. Which result is correct?', '28 % 4 == 4', 0
    UNION ALL SELECT 'A number 28 is checked for divisibility by 4. Which result is correct?', '28 / 4 == 0', 0
    UNION ALL SELECT 'A number 28 is checked for divisibility by 4. Which result is correct?', '28 // 4 == 1', 0
    UNION ALL SELECT 'An ATM needs to check whether an account balance is enough for a 200 rupee withdrawal. Which condition is correct?', 'balance >= 200', 1
    UNION ALL SELECT 'An ATM needs to check whether an account balance is enough for a 200 rupee withdrawal. Which condition is correct?', 'balance < 200', 0
    UNION ALL SELECT 'An ATM needs to check whether an account balance is enough for a 200 rupee withdrawal. Which condition is correct?', 'balance == 200', 0
    UNION ALL SELECT 'An ATM needs to check whether an account balance is enough for a 200 rupee withdrawal. Which condition is correct?', 'balance != 200', 0
) o ON o.question = mg.question
WHERE NOT EXISTS (
    SELECT 1 FROM mind_game_options mo
    WHERE mo.game_id = mg.id AND mo.option_text = o.option_text
);


-- Phase 10.2 reward integration
-- Synchronizes the existing rewards table without dropping or recreating it.
ALTER TABLE rewards
    MODIFY COLUMN reward_type ENUM(
        'Bonus Time',
        'XP',
        'Brain Game Bonus Points'
    ) NOT NULL;


-- Phase 11.1: Learning content for Levels 6-10

-- Lessons
INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Strings and Palindrome Checks',
       'A string is a sequence of characters. Python provides indexing, slicing, loops, and string methods for processing text. To check whether a string is a palindrome, compare its characters in forward and reverse directions. For this level, ignore spaces and capitalization before comparing.',
       'text = "Racecar"\nnormalized = text.lower().replace(" ", "")\nprint(normalized == normalized[::-1])'
FROM levels l
WHERE l.level_number = 6
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'Strings and Palindrome Checks'
);

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Lists and the Second Largest Number',
       'A list stores an ordered collection of values. Use len() for size, append() to add values, and a loop or built-in functions to inspect the values. To find the second largest distinct number, first find the largest value, then find the largest value that is different from it.',
       'numbers = [10, 20, 20, 7]\nlargest = max(numbers)\nsecond = max(n for n in numbers if n != largest)\nprint(second)'
FROM levels l
WHERE l.level_number = 7
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'Lists and the Second Largest Number'
);

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Tuples and Element Occurrences',
       'A tuple is an ordered, immutable collection of values. It is useful when a sequence should not change. Tuples support indexing and iteration, and the count() method returns how many times a value occurs.',
       'values = (2, 5, 2, 8, 2)\nprint(values.count(2))'
FROM levels l
WHERE l.level_number = 8
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'Tuples and Element Occurrences'
);

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Sets and Common Elements',
       'A set stores unique values and removes duplicates automatically. Set intersection identifies values that occur in two sets. The result can be converted to a sorted list for predictable output.',
       'left = {1, 2, 3, 5}\nright = {2, 4, 5}\ncommon = sorted(left & right)\nprint(common)'
FROM levels l
WHERE l.level_number = 9
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'Sets and Common Elements'
);

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Dictionaries and Character Frequency',
       'A dictionary stores key-value pairs. It is useful for counting items: use a character as the key and increment its value each time it appears. Sorted keys make frequency output consistent.',
       'text = "aabb"\nfrequency = {}\nfor char in text:\n    frequency[char] = frequency.get(char, 0) + 1\nfor char in sorted(frequency):\n    print(char + ":" + str(frequency[char]))'
FROM levels l
WHERE l.level_number = 10
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'Dictionaries and Character Frequency'
);

-- Coding problems
INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Check Palindrome',
       'Read one line of text and determine whether it is a palindrome. Ignore spaces and capitalization before comparison. Print Palindrome if the normalized text reads the same forward and backward; otherwise print Not Palindrome.',
       'One line containing text',
       'Palindrome or Not Palindrome',
       '1 <= text length <= 100; text may contain letters and spaces',
       'def solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 6
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Check Palindrome'
);

INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Find the Second Largest Number',
       'Read n integers and print the second largest distinct value. The input contains at least two distinct integers.',
       'The first line contains n. The second line contains n space-separated integers.',
       'One integer: the second largest distinct value',
       '2 <= n <= 100000; -1000000000 <= each value <= 1000000000',
       'def solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 7
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Find the Second Largest Number'
);

INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Count Element Occurrences',
       'Read n integers, store them as a tuple, then read a target integer and print how many times the target occurs in the tuple.',
       'The first line contains n. The second line contains n space-separated integers. The third line contains the target integer.',
       'One integer: the number of occurrences',
       '1 <= n <= 100000; -1000000000 <= value <= 1000000000',
       'def solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 8
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Count Element Occurrences'
);

INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Find Common Elements',
       'Read two lists of integers and print their common distinct elements in ascending order, separated by one space. If there are no common elements, print -1.',
       'The first line contains n, followed by n integers. The next line contains m, followed by m integers.',
       'Space-separated common elements in ascending order, or -1',
       '1 <= n, m <= 100000; -1000000000 <= each value <= 1000000000',
       'def solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 9
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Find Common Elements'
);

INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Character Frequency',
       'Read one line of text, ignore spaces, and convert all letters to lowercase. Print each distinct character and its count in lexicographic character order. Each result must be printed as character:count.',
       'One line containing text',
       'One character:count pair per line',
       '1 <= text length <= 1000; text may contain letters and spaces',
       'def solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 10
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Character Frequency'
);

-- Test cases: one visible and four hidden per coding problem
INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p
JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT 'racecar' AS input_data, 'Palindrome' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT 'hello', 'Not Palindrome', 1
    UNION ALL SELECT 'A man a plan a canal Panama', 'Palindrome', 1
    UNION ALL SELECT 'Python', 'Not Palindrome', 1
    UNION ALL SELECT 'Madam', 'Palindrome', 1
) c
WHERE l.level_number = 6 AND p.title = 'Check Palindrome'
AND NOT EXISTS (
    SELECT 1 FROM test_cases tc
    WHERE tc.problem_id = p.id
      AND tc.input_data = c.input_data
      AND tc.expected_output = c.expected_output
);


-- Phase 11.3: Learning content for Levels 16-20

-- Lessons
INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Linear Search',
       'Linear search examines array elements one at a time from left to right until the target is found or the array ends. It works on unsorted and sorted arrays. Step-by-step for [8, -3, 8, 5] and target 8: check index 0, find 8, and return 0. For a missing target, check every element and return -1. Best case: O(1) if the first element matches. Average case: O(n). Worst case: O(n) if the target is absent or last. Space complexity: O(1) for an iterative implementation.',
       'def linear_search(values, target):\n    for index, value in enumerate(values):\n        if value == target:\n            return index\n    return -1\n\nprint(linear_search([8, -3, 8, 5], 8))'
FROM levels l
WHERE l.level_number = 16
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'Linear Search'
);

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Binary Search',
       'Binary search finds a target in a sorted array by repeatedly dividing the remaining search interval in half. Maintain left and right boundaries. Repeatedly find the middle index: if the middle value equals the target, return the middle index for the basic algorithm; if the target is smaller, search the left half; otherwise search the right half. Example for [-5, -1, 2, 8, 12] and target 8: middle is 2 (value 2), search right, middle becomes 3 (value 8), and return 3. Best case: O(1). Average case: O(log n). Worst case: O(log n). Space complexity: O(1) iteratively; a recursive implementation uses O(log n) stack space.',
       'def binary_search(values, target):\n    left, right = 0, len(values) - 1\n    while left <= right:\n        middle = (left + right) // 2\n        if values[middle] == target:\n            return middle\n        if target < values[middle]:\n            right = middle - 1\n        else:\n            left = middle + 1\n    return -1\n\nprint(binary_search([-5, -1, 2, 8, 12], 8))'
FROM levels l
WHERE l.level_number = 17
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'Binary Search'
);

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Bubble Sort',
       'Bubble sort repeatedly compares adjacent elements and swaps them if they are in the wrong order. A complete pass moves the largest unsorted value to the end. Example for [5, 1, 4, 2]: pass 1 swaps to [1, 4, 2, 5], pass 2 moves 4 to [1, 2, 4, 5], and the list becomes sorted. Add an early-exit flag when a pass makes no swaps. Best case: O(n) for an already sorted array with early exit. Average case: O(n^2). Worst case: O(n^2). Space complexity: O(1) auxiliary space.',
       'def bubble_sort(values):\n    for end in range(len(values) - 1, 0, -1):\n        swapped = False\n        for index in range(end):\n            if values[index] > values[index + 1]:\n                values[index], values[index + 1] = values[index + 1], values[index]\n                swapped = True\n        if not swapped:\n            break\n    return values\n\nprint(bubble_sort([5, 1, 4, 2]))'
FROM levels l
WHERE l.level_number = 18
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'Bubble Sort'
);

-- Interview scenarios for Level 11
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l
JOIN (
    SELECT 'A calculator service receives n and must reuse the factorial logic. Which Python feature should encapsulate the calculation?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 'What is returned by factorial(0) in a well-defined factorial function?' AS question, 'Output Prediction'
    UNION ALL SELECT 'An iterative factorial function uses one loop and one result variable. What are its complexities?' AS question, 'Logic'
) q
WHERE l.level_number = 11
AND NOT EXISTS (
    SELECT 1 FROM mind_games mg
    WHERE mg.level_id = l.id AND mg.question = q.question
);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id, o.option_text, o.is_correct
FROM mind_games mg
JOIN levels l ON l.id = mg.level_id
JOIN (
    SELECT 'A calculator service receives n and must reuse the factorial logic. Which Python feature should encapsulate the calculation?' AS question, 'A named function' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'A calculator service receives n and must reuse the factorial logic. Which Python feature should encapsulate the calculation?', 'A global print loop', 0
    UNION ALL SELECT 'A calculator service receives n and must reuse the factorial logic. Which Python feature should encapsulate the calculation?', 'Only an undecorated lambda call', 0
    UNION ALL SELECT 'A calculator service receives n and must reuse the factorial logic. Which Python feature should encapsulate the calculation?', 'A duplicate script', 0
    UNION ALL SELECT 'What is returned by factorial(0) in a well-defined factorial function?' AS question, '1', 1
    UNION ALL SELECT 'What is returned by factorial(0) in a well-defined factorial function?', '0', 0
    UNION ALL SELECT 'What is returned by factorial(0) in a well-defined factorial function?', '-1', 0
    UNION ALL SELECT 'What is returned by factorial(0) in a well-defined factorial function?', 'Undefined', 0
    UNION ALL SELECT 'An iterative factorial function uses one loop and one result variable. What are its complexities?' AS question, 'O(n) time and O(1) space', 1
    UNION ALL SELECT 'An iterative factorial function uses one loop and one result variable. What are its complexities?', 'O(1) time and O(n) space', 0
    UNION ALL SELECT 'An iterative factorial function uses one loop and one result variable. What are its complexities?', 'O(n^2) time and O(n) space', 0
    UNION ALL SELECT 'An iterative factorial function uses one loop and one result variable. What are its complexities?', 'O(log n) time and O(log n) space', 0
) o ON o.question = mg.question
WHERE l.level_number = 11
AND NOT EXISTS (
    SELECT 1 FROM mind_game_options mo
    WHERE mo.game_id = mg.id AND mo.option_text = o.option_text
);

-- Interview scenarios for Level 13
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l
JOIN (
    SELECT 'A recursive Fibonacci function calls itself for n-1 and n-2. Which values are the base cases?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 'What is fibonacci(6) for a recursive implementation starting at 0 and 1?' AS question, 'Output Prediction'
    UNION ALL SELECT 'A direct recursive Fibonacci implementation repeats many subproblems. What are its usual time and stack-space complexities?' AS question, 'Logic'
) q
WHERE l.level_number = 13
AND NOT EXISTS (
    SELECT 1 FROM mind_games mg
    WHERE mg.level_id = l.id AND mg.question = q.question
);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id, o.option_text, o.is_correct
FROM mind_games mg
JOIN levels l ON l.id = mg.level_id
JOIN (
    SELECT 'A recursive Fibonacci function calls itself for n-1 and n-2. Which values are the base cases?' AS question, '0 and 1' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'A recursive Fibonacci function calls itself for n-1 and n-2. Which values are the base cases?', '-1 and 0', 0
    UNION ALL SELECT 'A recursive Fibonacci function calls itself for n-1 and n-2. Which values are the base cases?', '1 and 2', 0
    UNION ALL SELECT 'A recursive Fibonacci function calls itself for n-1 and n-2. Which values are the base cases?', 'No base case', 0
    UNION ALL SELECT 'What is fibonacci(6) for a recursive implementation starting at 0 and 1?' AS question, '8', 1
    UNION ALL SELECT 'What is fibonacci(6) for a recursive implementation starting at 0 and 1?', '6', 0
    UNION ALL SELECT 'What is fibonacci(6) for a recursive implementation starting at 0 and 1?', '13', 0
    UNION ALL SELECT 'What is fibonacci(6) for a recursive implementation starting at 0 and 1?', '5', 0
    UNION ALL SELECT 'A direct recursive Fibonacci implementation repeats many subproblems. What are its usual time and stack-space complexities?' AS question, 'O(2^n) time and O(n) space', 1
    UNION ALL SELECT 'A direct recursive Fibonacci implementation repeats many subproblems. What are its usual time and stack-space complexities?', 'O(n) time and O(1) space', 0
    UNION ALL SELECT 'A direct recursive Fibonacci implementation repeats many subproblems. What are its usual time and stack-space complexities?', 'O(log n) time and O(log n) space', 0
    UNION ALL SELECT 'A direct recursive Fibonacci implementation repeats many subproblems. What are its usual time and stack-space complexities?', 'O(n^2) time and O(n^2) space', 0
) o ON o.question = mg.question
WHERE l.level_number = 13
AND NOT EXISTS (
    SELECT 1 FROM mind_game_options mo
    WHERE mo.game_id = mg.id AND mo.option_text = o.option_text
);

-- Interview scenarios for Level 14
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l
JOIN (
    SELECT 'A Student object must store name and marks and expose a grade method. Which Python construct combines both data and behavior?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 'Which __init__ task is essential before a Student object can calculate a grade?' AS question, 'Logic'
    UNION ALL SELECT 'A class processes k Student objects once to print grades. What are its typical time and storage complexities?' AS question, 'Logic'
) q
WHERE l.level_number = 14
AND NOT EXISTS (
    SELECT 1 FROM mind_games mg
    WHERE mg.level_id = l.id AND mg.question = q.question
);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id, o.option_text, o.is_correct
FROM mind_games mg
JOIN levels l ON l.id = mg.level_id
JOIN (
    SELECT 'A Student object must store name and marks and expose a grade method. Which Python construct combines both data and behavior?' AS question, 'A class' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'A Student object must store name and marks and expose a grade method. Which Python construct combines both data and behavior?', 'A standalone integer', 0
    UNION ALL SELECT 'A Student object must store name and marks and expose a grade method. Which Python construct combines both data and behavior?', 'A plain text file only', 0
    UNION ALL SELECT 'A Student object must store name and marks and expose a grade method. Which Python construct combines both data and behavior?', 'A loop with no data', 0
    UNION ALL SELECT 'Which __init__ task is essential before a Student object can calculate a grade?' AS question, 'Assign name and marks attributes', 1
    UNION ALL SELECT 'Which __init__ task is essential before a Student object can calculate a grade?', 'Delete the object', 0
    UNION ALL SELECT 'Which __init__ task is essential before a Student object can calculate a grade?', 'Print every character', 0
    UNION ALL SELECT 'Which __init__ task is essential before a Student object can calculate a grade?', 'Convert the class to a tuple', 0
    UNION ALL SELECT 'A class processes k Student objects once to print grades. What are its typical time and storage complexities?' AS question, 'O(k) time and O(k) space', 1
    UNION ALL SELECT 'A class processes k Student objects once to print grades. What are its typical time and storage complexities?', 'O(1) time and O(k^2) space', 0
    UNION ALL SELECT 'A class processes k Student objects once to print grades. What are its typical time and storage complexities?', 'O(k log k) time and O(1) space', 0
    UNION ALL SELECT 'A class processes k Student objects once to print grades. What are its typical time and storage complexities?', 'O(k^2) time and O(k) space', 0
) o ON o.question = mg.question
WHERE l.level_number = 14
AND NOT EXISTS (
    SELECT 1 FROM mind_game_options mo
    WHERE mo.game_id = mg.id AND mo.option_text = o.option_text
);

-- Interview scenarios for Level 15
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l
JOIN (
    SELECT 'A BankAccount must keep balance private in practice and update it through deposit and withdraw methods. Which OOP principle is demonstrated?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 'An account has balance 100. What should withdraw(150) do instead of making the balance negative?' AS question, 'Logic'
    UNION ALL SELECT 'Each deposit or withdrawal performs one balance validation and update. What are its complexity guarantees?' AS question, 'Logic'
) q
WHERE l.level_number = 15
AND NOT EXISTS (
    SELECT 1 FROM mind_games mg
    WHERE mg.level_id = l.id AND mg.question = q.question
);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id, o.option_text, o.is_correct
FROM mind_games mg
JOIN levels l ON l.id = mg.level_id
JOIN (
    SELECT 'A BankAccount must keep balance private in practice and update it through deposit and withdraw methods. Which OOP principle is demonstrated?' AS question, 'Encapsulation' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'A BankAccount must keep balance private in practice and update it through deposit and withdraw methods. Which OOP principle is demonstrated?', 'Recursion', 0
    UNION ALL SELECT 'A BankAccount must keep balance private in practice and update it through deposit and withdraw methods. Which OOP principle is demonstrated?', 'Multiple inheritance', 0
    UNION ALL SELECT 'A BankAccount must keep balance private in practice and update it through deposit and withdraw methods. Which OOP principle is demonstrated?', 'Function shadowing', 0
    UNION ALL SELECT 'An account has balance 100. What should withdraw(150) do instead of making the balance negative?' AS question, 'Reject the withdrawal and preserve the balance', 1
    UNION ALL SELECT 'An account has balance 100. What should withdraw(150) do instead of making the balance negative?', 'Set the balance to -50', 0
    UNION ALL SELECT 'An account has balance 100. What should withdraw(150) do instead of making the balance negative?', 'Delete the account', 0
    UNION ALL SELECT 'An account has balance 100. What should withdraw(150) do instead of making the balance negative?', 'Reset the balance to 150', 0
    UNION ALL SELECT 'Each deposit or withdrawal performs one balance validation and update. What are its complexity guarantees?' AS question, 'O(1) time and O(1) space', 1
    UNION ALL SELECT 'Each deposit or withdrawal performs one balance validation and update. What are its complexity guarantees?', 'O(n) time and O(n) space', 0
    UNION ALL SELECT 'Each deposit or withdrawal performs one balance validation and update. What are its complexity guarantees?', 'O(log n) time and O(n) space', 0
    UNION ALL SELECT 'Each deposit or withdrawal performs one balance validation and update. What are its complexity guarantees?', 'O(n^2) time and O(1) space', 0
) o ON o.question = mg.question
WHERE l.level_number = 15
AND NOT EXISTS (
    SELECT 1 FROM mind_game_options mo
    WHERE mo.game_id = mg.id AND mo.option_text = o.option_text
);

-- Interview scenarios for Level 12
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l
JOIN (
    SELECT 'A dashboard sorts student tuples by descending marks and ascending names for ties. Which lambda key implements both rules?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 'Which Python function returns a new sorted list without changing the original list?' AS question, 'Logic'
    UNION ALL SELECT 'A ranking list contains k students and uses sorted() with a key. What sorting complexity does it normally have?' AS question, 'Logic'
) q
WHERE l.level_number = 12
AND NOT EXISTS (
    SELECT 1 FROM mind_games mg
    WHERE mg.level_id = l.id AND mg.question = q.question
);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id, o.option_text, o.is_correct
FROM mind_games mg
JOIN levels l ON l.id = mg.level_id
JOIN (
    SELECT 'A dashboard sorts student tuples by descending marks and ascending names for ties. Which lambda key implements both rules?' AS question, 'lambda item: (-item[1], item[0])' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'A dashboard sorts student tuples by descending marks and ascending names for ties. Which lambda key implements both rules?', 'lambda item: (item[1], item[0])', 0
    UNION ALL SELECT 'A dashboard sorts student tuples by descending marks and ascending names for ties. Which lambda key implements both rules?', 'lambda item: item[0]', 0
    UNION ALL SELECT 'A dashboard sorts student tuples by descending marks and ascending names for ties. Which lambda key implements both rules?', 'lambda item: (item[0], -item[1])', 0
    UNION ALL SELECT 'Which Python function returns a new sorted list without changing the original list?' AS question, 'sorted()', 1
    UNION ALL SELECT 'Which Python function returns a new sorted list without changing the original list?', 'append()', 0
    UNION ALL SELECT 'Which Python function returns a new sorted list without changing the original list?', 'pop()', 0
    UNION ALL SELECT 'Which Python function returns a new sorted list without changing the original list?', 'clear()', 0
    UNION ALL SELECT 'A ranking list contains k students and uses sorted() with a key. What sorting complexity does it normally have?' AS question, 'O(k log k) time', 1
    UNION ALL SELECT 'A ranking list contains k students and uses sorted() with a key. What sorting complexity does it normally have?', 'O(k) time', 0
    UNION ALL SELECT 'A ranking list contains k students and uses sorted() with a key. What sorting complexity does it normally have?', 'O(k^2) time', 0
    UNION ALL SELECT 'A ranking list contains k students and uses sorted() with a key. What sorting complexity does it normally have?', 'O(1) time', 0
) o ON o.question = mg.question
WHERE l.level_number = 12
AND NOT EXISTS (
    SELECT 1 FROM mind_game_options mo
    WHERE mo.game_id = mg.id AND mo.option_text = o.option_text
);

INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p
JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT '5\n10 20 20 7 15' AS input_data, '15' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT '6\n1 5 3 5 2 4', '4', 1
    UNION ALL SELECT '4\n-1 -5 -5 -2', '-2', 1
    UNION ALL SELECT '7\n100 100 90 80 70 60 50', '90', 1
    UNION ALL SELECT '3\n42 42 41', '41', 1
) c
WHERE l.level_number = 7 AND p.title = 'Find the Second Largest Number'
AND NOT EXISTS (
    SELECT 1 FROM test_cases tc
    WHERE tc.problem_id = p.id
      AND tc.input_data = c.input_data
      AND tc.expected_output = c.expected_output
);

INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p
JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT '6\n2 5 2 8 2 5\n2' AS input_data, '3' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT '5\n1 1 1 2 3\n1', '3', 1
    UNION ALL SELECT '4\n-4 0 -4 7\n-4', '2', 1
    UNION ALL SELECT '3\n9 8 7\n7', '1', 1
    UNION ALL SELECT '5\n100 200 100 300 100\n100', '3', 1
) c
WHERE l.level_number = 8 AND p.title = 'Count Element Occurrences'
AND NOT EXISTS (
    SELECT 1 FROM test_cases tc
    WHERE tc.problem_id = p.id
      AND tc.input_data = c.input_data
      AND tc.expected_output = c.expected_output
);

INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p
JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT '5\n1 2 3 4 5\n4\n2 4 6 8' AS input_data, '2 4' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT '4\n10 20 30 40\n3\n15 25 35', '-1', 1
    UNION ALL SELECT '6\n7 1 7 3 9 5\n5\n9 1 8 3 7', '1 3 7 9', 1
    UNION ALL SELECT '3\n-5 0 5\n3\n5 10 15', '5', 1
    UNION ALL SELECT '5\n4 4 2 2 1\n4\n2 3 4 4', '2 4', 1
) c
WHERE l.level_number = 9 AND p.title = 'Find Common Elements'
AND NOT EXISTS (
    SELECT 1 FROM test_cases tc
    WHERE tc.problem_id = p.id
      AND tc.input_data = c.input_data
      AND tc.expected_output = c.expected_output
);

INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p
JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT 'aabb' AS input_data, 'a:2\nb:2' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT 'racecar', 'a:2\nc:2\ne:1\nr:2', 1
    UNION ALL SELECT 'Hello World', 'd:1\ne:1\nh:1\nl:3\no:2\nr:1\nw:1', 1
    UNION ALL SELECT 'code is fun', 'c:1\nd:1\ne:1\nf:1\ni:1\nn:1\no:2\ns:1\nt:1\nu:1', 1
    UNION ALL SELECT '  Python  ', 'h:1\nn:1\no:1\np:1\nt:1\ny:1', 1
) c
WHERE l.level_number = 10 AND p.title = 'Character Frequency'
AND NOT EXISTS (
    SELECT 1 FROM test_cases tc
    WHERE tc.problem_id = p.id
      AND tc.input_data = c.input_data
      AND tc.expected_output = c.expected_output
);

-- Three interview-style scenario questions for Level 6
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l
JOIN (
    SELECT 'A username validator is asked to accept names that read the same forward and backward after removing spaces. Which string operation should first normalize the name?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 'A palindrome checker currently uses text[::-1] == text. It wrongly rejects Racecar because of capitalization. What should be added to the comparison?', 'Debugging'
    UNION ALL SELECT 'A document system stores an identifier containing only letters and spaces. Which approach can test it as a palindrome while ignoring spaces?', 'Logic'
) q
WHERE l.level_number = 6
AND NOT EXISTS (
    SELECT 1 FROM mind_games mg
    WHERE mg.level_id = l.id AND mg.question = q.question
);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id, o.option_text, o.is_correct
FROM mind_games mg
JOIN levels l ON l.id = mg.level_id
JOIN (
    SELECT 'A username validator is asked to accept names that read the same forward and backward after removing spaces. Which string operation should first normalize the name?' AS question, 'Convert to lowercase and replace spaces' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'A username validator is asked to accept names that read the same forward and backward after removing spaces. Which string operation should first normalize the name?', 'Reverse it without normalization', 0
    UNION ALL SELECT 'A username validator is asked to accept names that read the same forward and backward after removing spaces. Which string operation should first normalize the name?', 'Convert it to a set', 0
    UNION ALL SELECT 'A username validator is asked to accept names that read the same forward and backward after removing spaces. Which string operation should first normalize the name?', 'Sort its characters', 0
    UNION ALL SELECT 'A palindrome checker currently uses text[::-1] == text. It wrongly rejects Racecar because of capitalization. What should be added to the comparison?', 'Convert text to lowercase before reversing', 1
    UNION ALL SELECT 'A palindrome checker currently uses text[::-1] == text. It wrongly rejects Racecar because of capitalization. What should be added to the comparison?', 'Remove the reverse comparison', 0
    UNION ALL SELECT 'A palindrome checker currently uses text[::-1] == text. It wrongly rejects Racecar because of capitalization. What should be added to the comparison?', 'Replace every character with c', 0
    UNION ALL SELECT 'A palindrome checker currently uses text[::-1] == text. It wrongly rejects Racecar because of capitalization. What should be added to the comparison?', 'Convert text to a tuple', 0
    UNION ALL SELECT 'A document system stores an identifier containing only letters and spaces. Which approach can test it as a palindrome while ignoring spaces?', 'Remove spaces, normalize case, and compare with the reverse', 1
    UNION ALL SELECT 'A document system stores an identifier containing only letters and spaces. Which approach can test it as a palindrome while ignoring spaces?', 'Count only the spaces', 0
    UNION ALL SELECT 'A document system stores an identifier containing only letters and spaces. Which approach can test it as a palindrome while ignoring spaces?', 'Sort the identifier', 0
    UNION ALL SELECT 'A document system stores an identifier containing only letters and spaces. Which approach can test it as a palindrome while ignoring spaces?', 'Convert it to a dictionary', 0
) o ON o.question = mg.question
WHERE l.level_number = 6
AND NOT EXISTS (
    SELECT 1 FROM mind_game_options mo
    WHERE mo.game_id = mg.id AND mo.option_text = o.option_text
);

-- Three interview-style scenario questions for Level 7
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l
JOIN (
    SELECT 'An analytics report excludes duplicate scores and needs the second-best score. Which two-step list operation is appropriate?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 'Given scores = [9, 9, 8, 7], what value is the second largest distinct score?' AS question, 'Output Prediction'
    UNION ALL SELECT 'A ranking system must find the second largest distinct salary without sorting the list. Which approach avoids keeping duplicate largest values as candidates?' AS question, 'Logic'
) q
WHERE l.level_number = 7
AND NOT EXISTS (
    SELECT 1 FROM mind_games mg
    WHERE mg.level_id = l.id AND mg.question = q.question
);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id, o.option_text, o.is_correct
FROM mind_games mg
JOIN levels l ON l.id = mg.level_id
JOIN (
    SELECT 'An analytics report excludes duplicate scores and needs the second-best score. Which two-step list operation is appropriate?' AS question, 'Find max(), then find max() among values not equal to it' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'An analytics report excludes duplicate scores and needs the second-best score. Which two-step list operation is appropriate?', 'Add all values', 0
    UNION ALL SELECT 'An analytics report excludes duplicate scores and needs the second-best score. Which two-step list operation is appropriate?', 'Return the first value only', 0
    UNION ALL SELECT 'An analytics report excludes duplicate scores and needs the second-best score. Which two-step list operation is appropriate?', 'Convert the list to a set of zeros', 0
    UNION ALL SELECT 'Given scores = [9, 9, 8, 7], what value is the second largest distinct score?' AS question, '8', 1
    UNION ALL SELECT 'Given scores = [9, 9, 8, 7], what value is the second largest distinct score?', '9', 0
    UNION ALL SELECT 'Given scores = [9, 9, 8, 7], what value is the second largest distinct score?', '7', 0
    UNION ALL SELECT 'Given scores = [9, 9, 8, 7], what value is the second largest distinct score?', '0', 0
    UNION ALL SELECT 'A ranking system must find the second largest distinct salary without sorting the list. Which approach avoids keeping duplicate largest values as candidates?' AS question, 'Track the largest and a separate second-largest distinct value', 1
    UNION ALL SELECT 'A ranking system must find the second largest distinct salary without sorting the list. Which approach avoids keeping duplicate largest values as candidates?', 'Count every element as the second largest', 0
    UNION ALL SELECT 'A ranking system must find the second largest distinct salary without sorting the list. Which approach avoids keeping duplicate largest values as candidates?', 'Use the list length', 0
    UNION ALL SELECT 'A ranking system must find the second largest distinct salary without sorting the list. Which approach avoids keeping duplicate largest values as candidates?', 'Reverse the list without inspecting values', 0
) o ON o.question = mg.question
WHERE l.level_number = 7
AND NOT EXISTS (
    SELECT 1 FROM mind_game_options mo
    WHERE mo.game_id = mg.id AND mo.option_text = o.option_text
);

-- Three interview-style scenario questions for Level 8
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l
JOIN (
    SELECT 'A product log stores immutable transaction IDs in one tuple. Which built-in tuple operation counts a selected ID?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 'Given transactions = (7, 3, 7, 7, 2), what does transactions.count(7) return?' AS question, 'Output Prediction'
    UNION ALL SELECT 'A duplicate sensor reading must be counted inside an ordered sequence that will not be modified. Which collection is a strong fit?' AS question, 'Logic'
) q
WHERE l.level_number = 8
AND NOT EXISTS (
    SELECT 1 FROM mind_games mg
    WHERE mg.level_id = l.id AND mg.question = q.question
);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id, o.option_text, o.is_correct
FROM mind_games mg
JOIN levels l ON l.id = mg.level_id
JOIN (
    SELECT 'A product log stores immutable transaction IDs in one tuple. Which built-in tuple operation counts a selected ID?' AS question, 'count()' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'A product log stores immutable transaction IDs in one tuple. Which built-in tuple operation counts a selected ID?', 'append()', 0
    UNION ALL SELECT 'A product log stores immutable transaction IDs in one tuple. Which built-in tuple operation counts a selected ID?', 'clear()', 0
    UNION ALL SELECT 'A product log stores immutable transaction IDs in one tuple. Which built-in tuple operation counts a selected ID?', 'pop()', 0
    UNION ALL SELECT 'Given transactions = (7, 3, 7, 7, 2), what does transactions.count(7) return?' AS question, '3', 1
    UNION ALL SELECT 'Given transactions = (7, 3, 7, 7, 2), what does transactions.count(7) return?', '7', 0
    UNION ALL SELECT 'Given transactions = (7, 3, 7, 7, 2), what does transactions.count(7) return?', '5', 0
    UNION ALL SELECT 'Given transactions = (7, 3, 7, 7, 2), what does transactions.count(7) return?', '2', 0
    UNION ALL SELECT 'A duplicate sensor reading must be counted inside an ordered sequence that will not be modified. Which collection is a strong fit?' AS question, 'Tuple', 1
    UNION ALL SELECT 'A duplicate sensor reading must be counted inside an ordered sequence that will not be modified. Which collection is a strong fit?', 'Set', 0
    UNION ALL SELECT 'A duplicate sensor reading must be counted inside an ordered sequence that will not be modified. Which collection is a strong fit?', 'Dictionary without values', 0
    UNION ALL SELECT 'A duplicate sensor reading must be counted inside an ordered sequence that will not be modified. Which collection is a strong fit?', 'File only', 0
) o ON o.question = mg.question
WHERE l.level_number = 8
AND NOT EXISTS (
    SELECT 1 FROM mind_game_options mo
    WHERE mo.game_id = mg.id AND mo.option_text = o.option_text
);

-- Three interview-style scenario questions for Level 9
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l
JOIN (
    SELECT 'A website wants to find customer IDs present in both the premium and trial lists. Which set operation finds the overlap?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 'Given left = {1, 2, 2, 3} and right = {2, 3, 4}, what is left & right?' AS question, 'Output Prediction'
    UNION ALL SELECT 'Two attendance lists contain duplicates. Which collection automatically removes duplicate IDs before finding common attendance?' AS question, 'Logic'
) q
WHERE l.level_number = 9
AND NOT EXISTS (
    SELECT 1 FROM mind_games mg
    WHERE mg.level_id = l.id AND mg.question = q.question
);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id, o.option_text, o.is_correct
FROM mind_games mg
JOIN levels l ON l.id = mg.level_id
JOIN (
    SELECT 'A website wants to find customer IDs present in both the premium and trial lists. Which set operation finds the overlap?' AS question, 'Intersection' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'A website wants to find customer IDs present in both the premium and trial lists. Which set operation finds the overlap?', 'Union', 0
    UNION ALL SELECT 'A website wants to find customer IDs present in both the premium and trial lists. Which set operation finds the overlap?', 'Difference', 0
    UNION ALL SELECT 'A website wants to find customer IDs present in both the premium and trial lists. Which set operation finds the overlap?', 'Multiplication', 0
    UNION ALL SELECT 'Given left = {1, 2, 2, 3} and right = {2, 3, 4}, what is left & right?' AS question, '{2, 3}', 1
    UNION ALL SELECT 'Given left = {1, 2, 2, 3} and right = {2, 3, 4}, what is left & right?', '{1, 2, 3, 4}', 0
    UNION ALL SELECT 'Given left = {1, 2, 2, 3} and right = {2, 3, 4}, what is left & right?', '{1, 4}', 0
    UNION ALL SELECT 'Given left = {1, 2, 2, 3} and right = {2, 3, 4}, what is left & right?', '{2, 2, 3}', 0
    UNION ALL SELECT 'Two attendance lists contain duplicates. Which collection automatically removes duplicate IDs before finding common attendance?' AS question, 'Set', 1
    UNION ALL SELECT 'Two attendance lists contain duplicates. Which collection automatically removes duplicate IDs before finding common attendance?', 'Tuple', 0
    UNION ALL SELECT 'Two attendance lists contain duplicates. Which collection automatically removes duplicate IDs before finding common attendance?', 'List', 0
    UNION ALL SELECT 'Two attendance lists contain duplicates. Which collection automatically removes duplicate IDs before finding common attendance?', 'String', 0
) o ON o.question = mg.question
WHERE l.level_number = 9
AND NOT EXISTS (
    SELECT 1 FROM mind_game_options mo
    WHERE mo.game_id = mg.id AND mo.option_text = o.option_text
);

-- Three interview-style scenario questions for Level 10
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l
JOIN (
    SELECT 'A text analyzer needs to count how many times every character occurs. Which dictionary pattern updates one character count safely?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 'Given text = "aab", what dictionary is created by counting lowercase characters?' AS question, 'Output Prediction'
    UNION ALL SELECT 'A log parser must show character frequencies in alphabetical order. What should be done after building the frequency dictionary?' AS question, 'Logic'
) q
WHERE l.level_number = 10
AND NOT EXISTS (
    SELECT 1 FROM mind_games mg
    WHERE mg.level_id = l.id AND mg.question = q.question
);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id, o.option_text, o.is_correct
FROM mind_games mg
JOIN levels l ON l.id = mg.level_id
JOIN (
    SELECT 'A text analyzer needs to count how many times every character occurs. Which dictionary pattern updates one character count safely?' AS question, 'frequency[char] = frequency.get(char, 0) + 1' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'A text analyzer needs to count how many times every character occurs. Which dictionary pattern updates one character count safely?', 'frequency[char] = 0 without reading the old value', 0
    UNION ALL SELECT 'A text analyzer needs to count how many times every character occurs. Which dictionary pattern updates one character count safely?', 'Remove the character from the dictionary each time', 0
    UNION ALL SELECT 'A text analyzer needs to count how many times every character occurs. Which dictionary pattern updates one character count safely?', 'Store only the first character', 0
    UNION ALL SELECT 'Given text = "aab", what dictionary is created by counting lowercase characters?' AS question, "{'a': 2, 'b': 1}", 1
    UNION ALL SELECT 'Given text = "aab", what dictionary is created by counting lowercase characters?', "{'a': 1, 'b': 2}", 0
    UNION ALL SELECT 'Given text = "aab", what dictionary is created by counting lowercase characters?', "{'a': 3, 'b': 3}", 0
    UNION ALL SELECT 'Given text = "aab", what dictionary is created by counting lowercase characters?', "{'aa': 1, 'b': 1}", 0
    UNION ALL SELECT 'A log parser must show character frequencies in alphabetical order. What should be done after building the frequency dictionary?' AS question, 'Iterate over sorted(dictionary keys)', 1
    UNION ALL SELECT 'A log parser must show character frequencies in alphabetical order. What should be done after building the frequency dictionary?', 'Iterate in insertion order only', 0
    UNION ALL SELECT 'A log parser must show character frequencies in alphabetical order. What should be done after building the frequency dictionary?', 'Convert keys to a set and ignore sorting', 0
    UNION ALL SELECT 'A log parser must show character frequencies in alphabetical order. What should be done after building the frequency dictionary?', 'Delete all keys', 0
) o ON o.question = mg.question
WHERE l.level_number = 10
AND NOT EXISTS (
    SELECT 1 FROM mind_game_options mo
    WHERE mo.game_id = mg.id AND mo.option_text = o.option_text
);


-- Phase 11.2: Learning content for Levels 11-15

-- Lessons
INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Functions and Factorial',
       'A function is a reusable block of code with a name, parameters, and an optional return value. Parameters receive input, while return sends a result back to the caller. A factorial is the product of every positive integer from 1 through n. For example, factorial(5) is 1 * 2 * 3 * 4 * 5 = 120. Define factorial(n) and use a loop, handling n == 0 with 1 because zero factorial is conventionally 1. Time complexity: O(n). Space complexity: O(1) for this iterative function.',
       'def factorial(n):\n    result = 1\n    for number in range(2, n + 1):\n        result *= number\n    return result\n\nprint(factorial(5))'
FROM levels l
WHERE l.level_number = 11
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'Functions and Factorial'
);

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Lambda Functions and Sorting',
       'A lambda is a small anonymous function written with the lambda keyword. Lambdas are convenient as short key functions for sorting. sorted() returns a new sorted list and can accept a reverse argument or a key function. To sort students by marks from highest to lowest and break ties by name, use sorted(students, key=lambda student: (-student[1], student[0])). Time complexity: O(k log k), where k is the number of students. Space complexity: O(k) for Python sorting and the result list.',
       'students = [("Asha", 81), ("Ravi", 92), ("Meera", 92)]\nranked = sorted(students, key=lambda item: (-item[1], item[0]))\nfor name, marks in ranked:\n    print(name)'
FROM levels l
WHERE l.level_number = 12
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'Lambda Functions and Sorting'
);

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Recursion and Fibonacci',
       'Recursion occurs when a function calls itself with a smaller problem. Every recursive function needs a base case to stop. Fibonacci starts with fib(0) = 0 and fib(1) = 1; later values are fib(n) = fib(n-1) + fib(n-2). The direct recursive solution demonstrates recursion clearly. Time complexity: O(2^n) because branches repeat subproblems. Space complexity: O(n) for the maximum recursion stack.',
       'def fibonacci(n):\n    if n == 0:\n        return 0\n    if n == 1:\n        return 1\n    return fibonacci(n - 1) + fibonacci(n - 2)\n\nprint(fibonacci(7))'
FROM levels l
WHERE l.level_number = 13
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'Recursion and Fibonacci'
);

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Classes and Student Grades',
       'A class describes a type of object, while an object is a concrete instance of that class. __init__ initializes an object''s attributes, and methods operate on those attributes. A Student class can store name and marks, then calculate a letter grade. Typical grading: marks >= 90 is A, >= 75 is B, >= 60 is C, >= 40 is D, otherwise F. The algorithm iterates through k student objects once. Time complexity: O(k). Space complexity: O(k) when storing the student objects.',
       'class Student:\n    def __init__(self, name, marks):\n        self.name = name\n        self.marks = marks\n\n    def grade(self):\n        if self.marks >= 90:\n            return "A"\n        if self.marks >= 75:\n            return "B"\n        if self.marks >= 60:\n            return "C"\n        if self.marks >= 40:\n            return "D"\n        return "F"\n\nstudent = Student("Asha", 82)\nprint(student.name + ":" + student.grade())'
FROM levels l
WHERE l.level_number = 14
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'Classes and Student Grades'
);

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'OOP and Bank Accounts',
       'Object-oriented programming combines data and behavior in a class. Encapsulation keeps account state such as balance inside the object and exposes operations through methods. A BankAccount class can deposit money, withdraw money only when the balance is sufficient, and return the current balance. Each deposit or withdrawal validates and updates state in constant work. Time complexity: O(1) per operation. Space complexity: O(1).',
       'class BankAccount:\n    def __init__(self, balance):\n        self.balance = balance\n\n    def deposit(self, amount):\n        self.balance += amount\n\n    def withdraw(self, amount):\n        if amount <= self.balance:\n            self.balance -= amount\n            return True\n        return False\n\naccount = BankAccount(500)\naccount.deposit(100)\naccount.withdraw(50)\nprint(account.balance)'
FROM levels l
WHERE l.level_number = 15
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'OOP and Bank Accounts'
);

-- Coding problems
INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Calculate Factorial Using a Function',
       'Read an integer n and use a function named factorial(n) to calculate n factorial. Print the factorial result.',
       'One non-negative integer n',
       'One integer: n factorial',
       '0 <= n <= 20',
       'def factorial(n):\n    pass\n\ndef solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 11
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Calculate Factorial Using a Function'
);

INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Sort Students by Marks',
       'Read n student records and sort them from highest marks to lowest. If two students have equal marks, sort their names in ascending lexicographic order. Print one name per line.',
       'The first line contains n. Each of the next n lines contains a name and integer marks separated by a space.',
       'One student name per line in sorted order',
       '1 <= n <= 1000; names contain no spaces; 0 <= marks <= 100',
       'def solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 12
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Sort Students by Marks'
);

INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Fibonacci Using Recursion',
       'Read n and use a recursive function named fibonacci(n) to calculate the n-th Fibonacci number, where fibonacci(0) = 0 and fibonacci(1) = 1.',
       'One integer n',
       'One integer: fibonacci(n)',
       '0 <= n <= 30',
       'def fibonacci(n):\n    pass\n\ndef solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 13
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Fibonacci Using Recursion'
);

INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Student Grade Management',
       'Create a Student class with name and marks attributes and a grade() method. Read n records and print each student as name:grade in input order. Grades are A for marks >= 90, B for >= 75, C for >= 60, D for >= 40, and F below 40.',
       'The first line contains n. Each of the next n lines contains a name and integer marks separated by a space.',
       'One name:grade pair per line',
       '1 <= n <= 1000; names contain no spaces; 0 <= marks <= 100',
       'class Student:\n    pass\n\ndef solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 14
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Student Grade Management'
);

INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Bank Account Management',
       'Create a BankAccount class with an initial balance, deposit(amount), and withdraw(amount) methods. Process q operations in order and print the final balance. A withdrawal is successful only if amount <= current balance; otherwise print Insufficient Balance once and continue with the remaining operations.',
       'The first line contains the initial balance. The second line contains q. Each of the next q lines contains deposit amount or withdraw amount.',
       'Print Insufficient Balance on a separate line if any withdrawal fails, then print the final balance on the last line',
       '0 <= initial balance <= 1000000000; 1 <= q <= 1000; 0 <= amount <= 1000000000',
       'class BankAccount:\n    pass\n\ndef solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 15
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Bank Account Management'
);

-- Test cases: one visible and four hidden per coding problem
INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p
JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT '5' AS input_data, '120' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT '0', '1', 1
    UNION ALL SELECT '1', '1', 1
    UNION ALL SELECT '10', '3628800', 1
    UNION ALL SELECT '20', '2432902008176640000', 1
) c
WHERE l.level_number = 11 AND p.title = 'Calculate Factorial Using a Function'
AND NOT EXISTS (
    SELECT 1 FROM test_cases tc
    WHERE tc.problem_id = p.id
      AND tc.input_data = c.input_data
      AND tc.expected_output = c.expected_output
);

INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p
JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT '4\nAsha 81\nRavi 92\nMeera 92\nDev 75' AS input_data, 'Meera\nRavi\nAsha\nDev' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT '3\nZara 60\nAmit 60\nLeo 90', 'Leo\nAmit\nZara', 1
    UNION ALL SELECT '5\nNikhil 100\nAsha 100\nDev 50\nMeera 75\nLeo 75', 'Asha\nNikhil\nLeo\nMeera\nDev', 1
    UNION ALL SELECT '3\nC 0\nB 100\nA 50', 'B\nA\nC', 1
    UNION ALL SELECT '4\nRose 88\nBen 88\nAmy 88\nZed 20', 'Amy\nBen\nRose\nZed', 1
) c
WHERE l.level_number = 12 AND p.title = 'Sort Students by Marks'
AND NOT EXISTS (
    SELECT 1 FROM test_cases tc
    WHERE tc.problem_id = p.id
      AND tc.input_data = c.input_data
      AND tc.expected_output = c.expected_output
);

INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p
JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT '7' AS input_data, '13' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT '0', '0', 1
    UNION ALL SELECT '1', '1', 1
    UNION ALL SELECT '10', '55', 1
    UNION ALL SELECT '20', '6765', 1
) c
WHERE l.level_number = 13 AND p.title = 'Fibonacci Using Recursion'
AND NOT EXISTS (
    SELECT 1 FROM test_cases tc
    WHERE tc.problem_id = p.id
      AND tc.input_data = c.input_data
      AND tc.expected_output = c.expected_output
);

INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p
JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT '4\nAsha 92\nRavi 75\nMeera 59\nDev 39' AS input_data, 'Asha:A\nRavi:B\nMeera:D\nDev:F' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT '3\nZara 90\nAmit 60\nLeo 40', 'Zara:A\nAmit:C\nLeo:D', 1
    UNION ALL SELECT '5\nNikhil 100\nAsha 89\nDev 76\nMeera 61\nLeo 75', 'Nikhil:A\nAsha:B\nDev:B\nMeera:C\nLeo:B', 1
    UNION ALL SELECT '3\nC 0\nB 74\nA 75', 'C:F\nB:D\nA:B', 1
    UNION ALL SELECT '4\nRose 75\nBen 60\nAmy 90\nZed 40', 'Rose:B\nBen:C\nAmy:A\nZed:D', 1
) c
WHERE l.level_number = 14 AND p.title = 'Student Grade Management'
AND NOT EXISTS (
    SELECT 1 FROM test_cases tc
    WHERE tc.problem_id = p.id
      AND tc.input_data = c.input_data
      AND tc.expected_output = c.expected_output
);

INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p
JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT '100\n3\ndeposit 50\nwithdraw 80\nwithdraw 100' AS input_data, 'Insufficient Balance\n20' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT '500\n2\ndeposit 250\nwithdraw 700', '50', 1
    UNION ALL SELECT '0\n3\ndeposit 100\nwithdraw 101\nwithdraw 100', 'Insufficient Balance\n0', 1
    UNION ALL SELECT '1000\n3\nwithdraw 200\ndeposit 300\nwithdraw 1100', '0', 1
    UNION ALL SELECT '50\n4\ndeposit 50\nwithdraw 20\ndeposit 100\nwithdraw 180', '0', 1
) c
WHERE l.level_number = 15 AND p.title = 'Bank Account Management'
AND NOT EXISTS (
    SELECT 1 FROM test_cases tc
    WHERE tc.problem_id = p.id
      AND tc.input_data = c.input_data
      AND tc.expected_output = c.expected_output
);

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Merge Sort',
       'Merge sort divides an array into halves, recursively sorts each half, and merges the sorted halves. Step-by-step for [5, -1, 3, 2]: divide into [5, -1] and [3, 2], sort to [-1, 5] and [2, 3], then merge to [-1, 2, 3, 5]. The merge step compares the front elements and appends the smaller value. Best, average, and worst-case time complexity are O(n log n). Auxiliary space is O(n) for the temporary halves and merge arrays; the recursive call stack also uses O(log n), so common auxiliary space is described as O(n).',
       'def merge_sort(values):\n    if len(values) <= 1:\n        return values\n    middle = len(values) // 2\n    left = merge_sort(values[:middle])\n    right = merge_sort(values[middle:])\n    merged = []\n    i = j = 0\n    while i < len(left) and j < len(right):\n        if left[i] <= right[j]:\n            merged.append(left[i])\n            i += 1\n        else:\n            merged.append(right[j])\n            j += 1\n    merged.extend(left[i:])\n    merged.extend(right[j:])\n    return merged\n\nprint(merge_sort([5, -1, 3, 2]))'
FROM levels l
WHERE l.level_number = 19
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'Merge Sort'
);

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Quick Sort',
       'Quick sort selects a pivot, partitions values so smaller values are before it and larger values are after it, and recursively sorts both partitions. Example with pivot 4 in [4, 1, 7, 3, 2]: partition into [1, 3, 2] and [7], sort both partitions, then combine to [1, 2, 3, 4, 7]. Best and average cases are O(n log n). Worst case is O(n^2), for example when already sorted input is paired with a poor fixed pivot. Auxiliary space is O(log n) in an average balanced recursion and O(n) in the worst-case recursive stack.',
       'def quick_sort(values, low=0, high=None):\n    if high is None:\n        high = len(values) - 1\n    if low < high:\n        pivot_index = partition(values, low, high)\n        quick_sort(values, low, pivot_index - 1)\n        quick_sort(values, pivot_index + 1, high)\n    return values\n\ndef partition(values, low, high):\n    pivot = values[high]\n    i = low\n    for j in range(low, high):\n        if values[j] <= pivot:\n            values[i], values[j] = values[j], values[i]\n            i += 1\n    values[i], values[high] = values[high], values[i]\n    return i\n\nprint(quick_sort([4, 1, 7, 3, 2]))'
FROM levels l
WHERE l.level_number = 20
AND NOT EXISTS (
    SELECT 1 FROM lessons existing
    WHERE existing.level_id = l.id
      AND existing.title = 'Quick Sort'
);

-- Coding problems
INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Find Target Element Index',
       'Implement linear search to find the first index of target in an array. Scan elements from left to right. Print the first matching index, or -1 if the target is absent. This description requires linear search, but output test cases cannot prove which algorithm was implemented.',
       'The first line contains n. The second line contains n space-separated integers. The third line contains target.',
       'One integer: the first target index or -1',
       '1 <= n <= 100000; -1000000000 <= values and target <= 1000000000',
       'def linear_search(values, target):\n    pass\n\ndef solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 16
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Find Target Element Index'
);

INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Search in a Sorted Array',
       'Implement binary search to find target in a sorted array of distinct or duplicate integers. If target occurs multiple times, print any valid index; if absent, print -1. Search by repeatedly dividing the sorted search interval in half. Output tests verify the index result, not the implementation algorithm.',
       'The first line contains n. The second line contains n sorted space-separated integers. The third line contains target.',
       'One valid target index or -1',
       '1 <= n <= 100000; -1000000000 <= values and target <= 1000000000',
       'def binary_search(values, target):\n    pass\n\ndef solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 17
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Search in a Sorted Array'
);

INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Sort an Array Using Bubble Sort',
       'Implement bubble sort to sort n integers in ascending order. Repeatedly compare adjacent elements and swap out-of-order neighbors; continue passes until no swap is made. Print the sorted array separated by spaces.',
       'The first line contains n. The second line contains n space-separated integers.',
       'n integers in ascending order',
       '1 <= n <= 5000; -1000000000 <= values <= 1000000000',
       'def bubble_sort(values):\n    pass\n\ndef solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 18
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Sort an Array Using Bubble Sort'
);

INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Sort an Array Using Merge Sort',
       'Implement merge sort to sort n integers in ascending order. Recursively divide the array into halves, sort each half, and merge the sorted halves. Print the sorted array separated by spaces.',
       'The first line contains n. The second line contains n space-separated integers.',
       'n integers in ascending order',
       '1 <= n <= 100000; -1000000000 <= values <= 1000000000',
       'def merge_sort(values):\n    pass\n\ndef solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 19
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Sort an Array Using Merge Sort'
);

INSERT INTO problems (level_id, title, description, input_format, output_format, constraints_text, starter_code, max_points, free_attempts, penalty_points)
SELECT l.id, 'Sort an Array Using Quick Sort',
       'Implement quick sort to sort n integers in ascending order. Choose a pivot, partition values around it, and recursively sort the partitions. Print the sorted array separated by spaces.',
       'The first line contains n. The second line contains n space-separated integers.',
       'n integers in ascending order',
       '1 <= n <= 100000; -1000000000 <= values <= 1000000000',
       'def quick_sort(values):\n    pass\n\ndef solve():\n    pass\n\nsolve()', 100, 5, 10
FROM levels l
WHERE l.level_number = 20
AND NOT EXISTS (
    SELECT 1 FROM problems existing
    WHERE existing.level_id = l.id AND existing.title = 'Sort an Array Using Quick Sort'
);

-- Test cases: one visible and four hidden per coding problem
INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT '5\n8 -3 8 5 2\n8' AS input_data, '0' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT '5\n8 -3 8 5 2\n99', '-1', 1
    UNION ALL SELECT '4\n-9 -4 -9 0\n-9', '0', 1
    UNION ALL SELECT '1\n42\n42', '0', 1
    UNION ALL SELECT '6\n1 2 3 3 3 4\n3', '3', 1
) c
WHERE l.level_number = 16 AND p.title = 'Find Target Element Index'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT '5\n-5 -1 2 8 12\n8' AS input_data, '3' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT '5\n-5 -1 2 8 12\n7', '-1', 1
    UNION ALL SELECT '6\n-20 -10 -10 0 5 5\n-10', '1', 1
    UNION ALL SELECT '1\n42\n42', '0', 1
    UNION ALL SELECT '7\n-100 -50 0 0 25 50 100\n25', '5', 1
) c
WHERE l.level_number = 17 AND p.title = 'Search in a Sorted Array'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT '5\n5 1 4 2 8' AS input_data, '1 2 4 5 8' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT '6\n3 -1 3 0 -5 2', '-5 -1 0 2 3 3', 1
    UNION ALL SELECT '1\n-42', '-42', 1
    UNION ALL SELECT '4\n9 9 -9 -9', '-9 -9 9 9', 1
    UNION ALL SELECT '7\n100 2 7 2 -3 0 100', '-3 0 2 2 7 100 100', 1
) c
WHERE l.level_number = 18 AND p.title = 'Sort an Array Using Bubble Sort'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT '5\n5 -1 3 2 8' AS input_data, '-1 2 3 5 8' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT '6\n3 -1 3 0 -5 2', '-5 -1 0 2 3 3', 1
    UNION ALL SELECT '1\n42', '42', 1
    UNION ALL SELECT '4\n9 9 -9 -9', '-9 -9 9 9', 1
    UNION ALL SELECT '7\n100 2 7 2 -3 0 100', '-3 0 2 2 7 100 100', 1
) c
WHERE l.level_number = 19 AND p.title = 'Sort an Array Using Merge Sort'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

INSERT INTO test_cases (problem_id, input_data, expected_output, is_hidden)
SELECT p.id, c.input_data, c.expected_output, c.is_hidden
FROM problems p JOIN levels l ON l.id = p.level_id
JOIN (
    SELECT '5\n4 1 7 3 2' AS input_data, '1 2 3 4 7' AS expected_output, 0 AS is_hidden
    UNION ALL SELECT '6\n3 -1 3 0 -5 2', '-5 -1 0 2 3 3', 1
    UNION ALL SELECT '1\n-42', '-42', 1
    UNION ALL SELECT '4\n9 9 -9 -9', '-9 -9 9 9', 1
    UNION ALL SELECT '7\n100 2 7 2 -3 0 100', '-3 0 2 2 7 100 100', 1
) c
WHERE l.level_number = 20 AND p.title = 'Sort an Array Using Quick Sort'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

-- Interview scenarios for Level 16
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l JOIN (
    SELECT 'An unsorted inventory array must find the first matching SKU. Which search checks elements sequentially?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 'For a linear search, what is the worst-case time complexity?' AS question, 'Logic'
    UNION ALL SELECT 'A linear search function uses only a loop counter and no extra array. What is its auxiliary space complexity?' AS question, 'Logic'
) q WHERE l.level_number=16
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
    SELECT 'An unsorted inventory array must find the first matching SKU. Which search checks elements sequentially?' AS question, 'Linear search' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'An unsorted inventory array must find the first matching SKU. Which search checks elements sequentially?', 'Binary search', 0
    UNION ALL SELECT 'An unsorted inventory array must find the first matching SKU. Which search checks elements sequentially?', 'Merge sort', 0
    UNION ALL SELECT 'An unsorted inventory array must find the first matching SKU. Which search checks elements sequentially?', 'Hashing every value', 0
    UNION ALL SELECT 'For a linear search, what is the worst-case time complexity?' AS question, 'O(n)', 1
    UNION ALL SELECT 'For a linear search, what is the worst-case time complexity?', 'O(log n)', 0
    UNION ALL SELECT 'For a linear search, what is the worst-case time complexity?', 'O(n log n)', 0
    UNION ALL SELECT 'For a linear search, what is the worst-case time complexity?', 'O(1)', 0
    UNION ALL SELECT 'A linear search function uses only a loop counter and no extra array. What is its auxiliary space complexity?' AS question, 'O(1)', 1
    UNION ALL SELECT 'A linear search function uses only a loop counter and no extra array. What is its auxiliary space complexity?', 'O(n)', 0
    UNION ALL SELECT 'A linear search function uses only a loop counter and no extra array. What is its auxiliary space complexity?', 'O(log n)', 0
    UNION ALL SELECT 'A linear search function uses only a loop counter and no extra array. What is its auxiliary space complexity?', 'O(n^2)', 0
) o ON o.question=mg.question WHERE l.level_number=16
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);

-- Interview scenarios for Level 19
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l JOIN (
    SELECT 'A sorting algorithm divides an array, sorts halves recursively, and merges them. Which algorithm is this?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 'What is merge sort''s worst-case time complexity?' AS question, 'Logic'
    UNION ALL SELECT 'Merge sort uses temporary arrays and a recursive call stack. What auxiliary space is typically reported?' AS question, 'Logic'
) q WHERE l.level_number=19
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
    SELECT 'A sorting algorithm divides an array, sorts halves recursively, and merges them. Which algorithm is this?' AS question, 'Merge sort' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'A sorting algorithm divides an array, sorts halves recursively, and merges them. Which algorithm is this?', 'Bubble sort', 0
    UNION ALL SELECT 'A sorting algorithm divides an array, sorts halves recursively, and merges them. Which algorithm is this?', 'Quick sort', 0
    UNION ALL SELECT 'A sorting algorithm divides an array, sorts halves recursively, and merges them. Which algorithm is this?', 'Linear search', 0
    UNION ALL SELECT 'What is merge sort''s worst-case time complexity?' AS question, 'O(n log n)', 1
    UNION ALL SELECT 'What is merge sort''s worst-case time complexity?', 'O(n)', 0
    UNION ALL SELECT 'What is merge sort''s worst-case time complexity?', 'O(n^2)', 0
    UNION ALL SELECT 'What is merge sort''s worst-case time complexity?', 'O(log n)', 0
    UNION ALL SELECT 'Merge sort uses temporary arrays and a recursive call stack. What auxiliary space is typically reported?' AS question, 'O(n)', 1
    UNION ALL SELECT 'Merge sort uses temporary arrays and a recursive call stack. What auxiliary space is typically reported?', 'O(1)', 0
    UNION ALL SELECT 'Merge sort uses temporary arrays and a recursive call stack. What auxiliary space is typically reported?', 'O(log n)', 0
    UNION ALL SELECT 'Merge sort uses temporary arrays and a recursive call stack. What auxiliary space is typically reported?', 'O(n log n)', 0
) o ON o.question=mg.question WHERE l.level_number=19
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);

-- Interview scenarios for Level 20
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l JOIN (
    SELECT 'A sorting algorithm chooses a pivot and partitions values around it. Which algorithm is this?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 'What is quick sort''s average-case time complexity?' AS question, 'Logic'
    UNION ALL SELECT 'What can happen to quick sort time complexity with a poor pivot on sorted input?' AS question, 'Logic'
) q WHERE l.level_number=20
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
    SELECT 'A sorting algorithm chooses a pivot and partitions values around it. Which algorithm is this?' AS question, 'Quick sort' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'A sorting algorithm chooses a pivot and partitions values around it. Which algorithm is this?', 'Merge sort', 0
    UNION ALL SELECT 'A sorting algorithm chooses a pivot and partitions values around it. Which algorithm is this?', 'Bubble sort', 0
    UNION ALL SELECT 'A sorting algorithm chooses a pivot and partitions values around it. Which algorithm is this?', 'Linear search', 0
    UNION ALL SELECT 'What is quick sort''s average-case time complexity?' AS question, 'O(n log n)', 1
    UNION ALL SELECT 'What is quick sort''s average-case time complexity?', 'O(n)', 0
    UNION ALL SELECT 'What is quick sort''s average-case time complexity?', 'O(n^2)', 0
    UNION ALL SELECT 'What is quick sort''s average-case time complexity?', 'O(log n)', 0
    UNION ALL SELECT 'What can happen to quick sort time complexity with a poor pivot on sorted input?' AS question, 'It can degrade to O(n^2)', 1
    UNION ALL SELECT 'What can happen to quick sort time complexity with a poor pivot on sorted input?', 'It becomes O(1)', 0
    UNION ALL SELECT 'What can happen to quick sort time complexity with a poor pivot on sorted input?', 'It becomes O(log n)', 0
    UNION ALL SELECT 'What can happen to quick sort time complexity with a poor pivot on sorted input?', 'It becomes O(n log n) in every case', 0
) o ON o.question=mg.question WHERE l.level_number=20
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);

-- Interview scenarios for Level 17
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l JOIN (
    SELECT 'A sorted employee table needs fast target lookup. Which algorithm repeatedly halves the search interval?' AS question, 'Logic' AS game_type
    UNION ALL SELECT 'What is binary search''s worst-case time complexity?' AS question, 'Logic'
    UNION ALL SELECT 'An iterative binary search uses left, right, and middle variables. What is its space complexity?' AS question, 'Logic'
) q WHERE l.level_number=17
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
    SELECT 'A sorted employee table needs fast target lookup. Which algorithm repeatedly halves the search interval?' AS question, 'Binary search' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'A sorted employee table needs fast target lookup. Which algorithm repeatedly halves the search interval?', 'Linear search', 0
    UNION ALL SELECT 'A sorted employee table needs fast target lookup. Which algorithm repeatedly halves the search interval?', 'Bubble sort', 0
    UNION ALL SELECT 'A sorted employee table needs fast target lookup. Which algorithm repeatedly halves the search interval?', 'Merge only', 0
    UNION ALL SELECT 'What is binary search''s worst-case time complexity?' AS question, 'O(log n)', 1
    UNION ALL SELECT 'What is binary search''s worst-case time complexity?', 'O(n)', 0
    UNION ALL SELECT 'What is binary search''s worst-case time complexity?', 'O(n log n)', 0
    UNION ALL SELECT 'What is binary search''s worst-case time complexity?', 'O(n^2)', 0
    UNION ALL SELECT 'An iterative binary search uses left, right, and middle variables. What is its space complexity?' AS question, 'O(1)', 1
    UNION ALL SELECT 'An iterative binary search uses left, right, and middle variables. What is its space complexity?', 'O(n)', 0
    UNION ALL SELECT 'An iterative binary search uses left, right, and middle variables. What is its space complexity?', 'O(log n) stack space', 0
    UNION ALL SELECT 'An iterative binary search uses left, right, and middle variables. What is its space complexity?', 'O(n log n)', 0
) o ON o.question=mg.question WHERE l.level_number=17
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);

-- Interview scenarios for Level 18
INSERT INTO mind_games (level_id, question, game_type, time_limit, reward_seconds)
SELECT l.id, q.question, q.game_type, 60, 60
FROM levels l JOIN (
    SELECT 'A small array is sorted using repeated adjacent swaps. Which sorting algorithm is this?' AS question, 'Logic' AS game_type
    UNION ALL     SELECT 'A bubble-sort implementation includes an early-exit flag. What is its best-case time complexity?' AS question, 'Logic'
    UNION ALL SELECT 'Bubble sort swaps elements in place and stores only loop variables. What is its auxiliary space complexity?' AS question, 'Logic'
) q WHERE l.level_number=18
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options (game_id, option_text, is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
    SELECT 'A small array is sorted using repeated adjacent swaps. Which sorting algorithm is this?' AS question, 'Bubble sort' AS option_text, 1 AS is_correct
    UNION ALL SELECT 'A small array is sorted using repeated adjacent swaps. Which sorting algorithm is this?', 'Merge sort', 0
    UNION ALL SELECT 'A small array is sorted using repeated adjacent swaps. Which sorting algorithm is this?', 'Quick sort', 0
    UNION ALL SELECT 'A small array is sorted using repeated adjacent swaps. Which sorting algorithm is this?', 'Binary search', 0
    UNION ALL     SELECT 'A bubble-sort implementation includes an early-exit flag. What is its best-case time complexity?' AS question, 'O(n)', 1
    UNION ALL SELECT 'A bubble-sort implementation includes an early-exit flag. What is its best-case time complexity?', 'O(n^2)', 0
    UNION ALL SELECT 'A bubble-sort implementation includes an early-exit flag. What is its best-case time complexity?', 'O(log n)', 0
    UNION ALL SELECT 'A bubble-sort implementation includes an early-exit flag. What is its best-case time complexity?', 'O(n log n)', 0
    UNION ALL SELECT 'Bubble sort swaps elements in place and stores only loop variables. What is its auxiliary space complexity?' AS question, 'O(1)', 1
    UNION ALL SELECT 'Bubble sort swaps elements in place and stores only loop variables. What is its auxiliary space complexity?', 'O(n)', 0
    UNION ALL SELECT 'Bubble sort swaps elements in place and stores only loop variables. What is its auxiliary space complexity?', 'O(log n)', 0
    UNION ALL SELECT 'Bubble sort swaps elements in place and stores only loop variables. What is its auxiliary space complexity?', 'O(n log n)', 0
) o ON o.question=mg.question WHERE l.level_number=18
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);


-- Phase 11.4: Learning content for Levels 21-25

-- Lessons
INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Singly Linked Lists and Reversal',
       'A singly linked list stores nodes where each node contains a value and a reference to the next node. Reversal changes the direction of these references. Step-by-step for 1 -> 2 -> 3: keep prev as None, save next, set 2.next = None, move prev and current forward. After processing 3, the links become 3 -> 2 -> 1. Iterative reversal uses a Node class and three pointers. Time complexity: O(n). Auxiliary space: O(1).',
       'class Node:\n    def __init__(self, value):\n        self.value = value\n        self.next = None\n\ndef reverse(head):\n    previous = None\n    current = head\n    while current:\n        following = current.next\n        current.next = previous\n        previous = current\n        current = following\n    return previous'
FROM levels l
WHERE l.level_number=21
AND NOT EXISTS (SELECT 1 FROM lessons existing WHERE existing.level_id=l.id AND existing.title='Singly Linked Lists and Reversal');

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Stacks and Valid Parentheses',
       'A stack is a Last-In, First-Out structure. Push adds a value to the top and pop removes it. For valid parentheses, scan left to right and push (, [, or {. When a closing bracket appears, it must match the top opening bracket and that bracket must be popped. After the scan, the stack must be empty. Step-by-step for {([])}: push three opens, match and pop closes in reverse, then finish with an empty stack. Time complexity: O(n). Auxiliary space: O(n) for unmatched opening brackets.',
       'def valid_parentheses(text):\n    stack = []\n    pairs = {\")\": \"(\", \"}\": \"{\", \"]\": \"[\"}\n    for char in text:\n        if char in \"([{\":\n            stack.append(char)\n        elif char in \")} ]\".replace(\" \", \"\"):\n            if not stack or stack.pop() != pairs[char]:\n                return False\n    return not stack\n\nprint(valid_parentheses(\"{([])}\"))'
FROM levels l
WHERE l.level_number=22
AND NOT EXISTS (SELECT 1 FROM lessons existing WHERE existing.level_id=l.id AND existing.title='Stacks and Valid Parentheses');

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Queues and Operations',
       'A queue is a First-In, First-Out structure. Enqueue adds at the rear and dequeue removes from the front. Python collections.deque supports append() for enqueue and popleft() for dequeue in O(1) time. Common outputs include -1 for dequeue or front on an empty queue and the current size. Step-by-step for enqueue 10, enqueue 20, dequeue, front: queue becomes [20], dequeue returns 10, front returns 20. Time complexity: O(1) per enqueue/dequeue/front/size operation. Space complexity: O(n) for queue elements.',
       'from collections import deque\n\nqueue = deque()\nqueue.append(10)\nqueue.append(20)\nprint(queue.popleft())\nprint(queue[0])'
FROM levels l
WHERE l.level_number=23
AND NOT EXISTS (SELECT 1 FROM lessons existing WHERE existing.level_id=l.id AND existing.title='Queues and Operations');

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Hashing and Two Sum',
       'Hashing uses a dictionary or set to retrieve previously seen values in expected constant time. In Two Sum, scan the array left to right and calculate complement = target - current. If complement is already in the dictionary, the pair uses its saved index and the current index. Otherwise save the current value and index. Step-by-step for [2, 7, 11, 15], target 9: 2 is saved, 7 sees complement 2, and returns [0, 1]. Average time complexity: O(n). Average space complexity: O(n).',
       'def two_sum(values, target):\n    seen = {}\n    for index, value in enumerate(values):\n        complement = target - value\n        if complement in seen:\n            return [seen[complement], index]\n        seen[value] = index\n    return [-1, -1]\n\nprint(two_sum([2, 7, 11, 15], 9))'
FROM levels l
WHERE l.level_number=24
AND NOT EXISTS (SELECT 1 FROM lessons existing WHERE existing.level_id=l.id AND existing.title='Hashing and Two Sum');

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Min Heaps',
       'A min heap is an array-based complete binary tree where every parent is no larger than its children. Insert places a value at the end, then moves it upward by swap operations. Extract minimum removes the root, moves the last value to the root, and moves it downward. Step-by-step for insert 5, 2, 8: heap is [2, 5, 8]; extract returns 2 and remaining root becomes 5. Insert and extract-min take O(log n) time. Building with repeated inserts can take O(n log n), while heap operations use O(1) auxiliary space.',
       'import heapq\n\nheap = []\nfor value in (5, 2, 8):\n    heapq.heappush(heap, value)\nprint(heapq.heappop(heap))\nprint(heap)'
FROM levels l
WHERE l.level_number=25
AND NOT EXISTS (SELECT 1 FROM lessons existing WHERE existing.level_id=l.id AND existing.title='Min Heaps');

-- Coding problems
INSERT INTO problems (level_id,title,description,input_format,output_format,constraints_text,starter_code,max_points,free_attempts,penalty_points)
SELECT l.id,'Reverse a Singly Linked List',
       'Use singly linked list operations to reverse the linked list represented by the input values, and print the reversed values. The iterative solution should save the next node before changing the current node''s next link.',
       'The first line contains n. The second line contains n space-separated integers.',
       'n integers in reverse order separated by spaces',
       '1 <= n <= 100000; -1000000000 <= values <= 1000000000',
       'class Node:\n    def __init__(self, value):\n        self.value = value\n        self.next = None\n\ndef reverse(head):\n    pass\n\ndef solve():\n    pass\n\nsolve()',100,5,10
FROM levels l WHERE l.level_number=21
AND NOT EXISTS (SELECT 1 FROM problems existing WHERE existing.level_id=l.id AND existing.title='Reverse a Singly Linked List');

INSERT INTO problems (level_id,title,description,input_format,output_format,constraints_text,starter_code,max_points,free_attempts,penalty_points)
SELECT l.id,'Valid Parentheses',
       'Read one string containing parentheses, square brackets, and curly braces. Implement a stack that pushes opening brackets and pops only for matching closing brackets. Print Valid if every closing bracket matches the most recent unmatched opening bracket and the stack is empty; otherwise print Invalid.',
       'One line containing a bracket string',
       'Valid or Invalid',
       '1 <= string length <= 100000; characters are (, ), [, ], {, or }',
       'def valid_parentheses(text):\n    pass\n\ndef solve():\n    pass\n\nsolve()',100,5,10
FROM levels l WHERE l.level_number=22
AND NOT EXISTS (SELECT 1 FROM problems existing WHERE existing.level_id=l.id AND existing.title='Valid Parentheses');

INSERT INTO problems (level_id,title,description,input_format,output_format,constraints_text,starter_code,max_points,free_attempts,penalty_points)
SELECT l.id,'Implement Queue Operations',
       'Implement a FIFO queue and process q operations. ENQUEUE x adds x; DEQUEUE prints and removes the front, or -1 for an empty queue; FRONT prints the front, or -1 for an empty queue; SIZE prints the number of queued elements.',
       'The first line contains q. Each of the next q lines contains an operation.',
       'One result per DEQUEUE, FRONT, or SIZE operation, in input order',
       '1 <= q <= 100000; -1000000000 <= x <= 1000000000',
       'from collections import deque\n\ndef solve():\n    pass\n\nsolve()',100,5,10
FROM levels l WHERE l.level_number=23
AND NOT EXISTS (SELECT 1 FROM problems existing WHERE existing.level_id=l.id AND existing.title='Implement Queue Operations');

INSERT INTO problems (level_id,title,description,input_format,output_format,constraints_text,starter_code,max_points,free_attempts,penalty_points)
SELECT l.id,'Two Sum',
       'Read n integers and a target. Implement a hash-based lookup that finds two distinct indices i and j whose values sum to target. Print i j separated by a space. If no pair exists, print -1 -1. For multiple valid pairs, print the first pair found while scanning from left to right.',
       'The first line contains n. The second line contains n space-separated integers. The third line contains target.',
       'Two zero-based indices i j or -1 -1',
       '2 <= n <= 100000; -1000000000 <= values and target <= 1000000000',
       'def two_sum(values, target):\n    pass\n\ndef solve():\n    pass\n\nsolve()',100,5,10
FROM levels l WHERE l.level_number=24
AND NOT EXISTS (SELECT 1 FROM problems existing WHERE existing.level_id=l.id AND existing.title='Two Sum');

INSERT INTO problems (level_id,title,description,input_format,output_format,constraints_text,starter_code,max_points,free_attempts,penalty_points)
SELECT l.id,'Implement a Min Heap',
       'Implement a min heap and process q operations. INSERT x inserts x. EXTRACT_MIN prints and removes the minimum value, or -1 if the heap is empty. The heap operations must preserve the minimum at the root.',
       'The first line contains q. Each of the next q lines contains INSERT x or EXTRACT_MIN.',
       'One value per EXTRACT_MIN operation, in input order',
       '1 <= q <= 100000; -1000000000 <= x <= 1000000000',
       'import heapq\n\ndef solve():\n    pass\n\nsolve()',100,5,10
FROM levels l WHERE l.level_number=25
AND NOT EXISTS (SELECT 1 FROM problems existing WHERE existing.level_id=l.id AND existing.title='Implement a Min Heap');

-- Test cases: one visible and four hidden per coding problem
INSERT INTO test_cases(problem_id,input_data,expected_output,is_hidden)
SELECT p.id,c.input_data,c.expected_output,c.is_hidden FROM problems p JOIN levels l ON l.id=p.level_id JOIN (
 SELECT '5\n1 2 3 4 5' AS input_data,'5 4 3 2 1' AS expected_output,0 AS is_hidden
 UNION ALL SELECT '1\n42','42',1
 UNION ALL SELECT '6\n-3 0 -3 8 2 9','9 2 8 -3 0 -3',1
 UNION ALL SELECT '4\n7 7 7 7','7 7 7 7',1
 UNION ALL SELECT '5\n-10 -5 0 5 10','10 5 0 -5 -10',1
) c ON TRUE WHERE l.level_number=21 AND p.title='Reverse a Singly Linked List'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

INSERT INTO test_cases(problem_id,input_data,expected_output,is_hidden)
SELECT p.id,c.input_data,c.expected_output,c.is_hidden FROM problems p JOIN levels l ON l.id=p.level_id JOIN (
 SELECT '()[]{}' AS input_data,'Valid' AS expected_output,0 AS is_hidden
 UNION ALL SELECT '(]' ,'Invalid',1
 UNION ALL SELECT '{[()]}' ,'Valid',1
 UNION ALL SELECT '(((' ,'Invalid',1
 UNION ALL SELECT '[]]' ,'Invalid',1
) c ON TRUE WHERE l.level_number=22 AND p.title='Valid Parentheses'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

INSERT INTO test_cases(problem_id,input_data,expected_output,is_hidden)
SELECT p.id,c.input_data,c.expected_output,c.is_hidden FROM problems p JOIN levels l ON l.id=p.level_id JOIN (
 SELECT '6\nENQUEUE 10\nENQUEUE 20\nDEQUEUE\nFRONT\nSIZE\nDEQUEUE' AS input_data,'10\n20\n1\n20' AS expected_output,0 AS is_hidden
 UNION ALL SELECT '4\nDEQUEUE\nFRONT\nSIZE\nENQUEUE 7','-1\n-1\n0',1
 UNION ALL SELECT '5\nENQUEUE -5\nENQUEUE -5\nDEQUEUE\nDEQUEUE\nFRONT','-5\n-5\n-1',1
 UNION ALL SELECT '3\nENQUEUE 1\nENQUEUE 2\nSIZE','2',1
 UNION ALL SELECT '7\nENQUEUE 100\nFRONT\nDEQUEUE\nDEQUEUE\nSIZE\nENQUEUE -1\nFRONT','100\n100\n-1\n0\n-1',1
) c ON TRUE WHERE l.level_number=23 AND p.title='Implement Queue Operations'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

INSERT INTO test_cases(problem_id,input_data,expected_output,is_hidden)
SELECT p.id,c.input_data,c.expected_output,c.is_hidden FROM problems p JOIN levels l ON l.id=p.level_id JOIN (
 SELECT '4\n2 7 11 15\n9' AS input_data,'0 1' AS expected_output,0 AS is_hidden
 UNION ALL SELECT '4\n-3 4 3 8\n0','0 2',1
 UNION ALL SELECT '5\n1 2 3 4 5\n10','1 4',1
 UNION ALL SELECT '3\n5 5 5\n10','0 1',1
 UNION ALL SELECT '4\n-10 -5 3 7\n-15','0 1',1
) c ON TRUE WHERE l.level_number=24 AND p.title='Two Sum'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

INSERT INTO test_cases(problem_id,input_data,expected_output,is_hidden)
SELECT p.id,c.input_data,c.expected_output,c.is_hidden FROM problems p JOIN levels l ON l.id=p.level_id JOIN (
 SELECT '5\nINSERT 5\nINSERT 2\nINSERT 8\nEXTRACT_MIN\nEXTRACT_MIN' AS input_data,'2\n5' AS expected_output,0 AS is_hidden
 UNION ALL SELECT '4\nEXTRACT_MIN\nINSERT -3\nINSERT -3\nEXTRACT_MIN','-1\n-3',1
 UNION ALL SELECT '6\nINSERT 10\nINSERT 10\nINSERT 1\nEXTRACT_MIN\nEXTRACT_MIN\nEXTRACT_MIN','1\n10\n10',1
 UNION ALL SELECT '3\nINSERT 7\nEXTRACT_MIN\nEXTRACT_MIN','7\n-1',1
 UNION ALL SELECT '8\nINSERT 0\nINSERT -100\nINSERT 100\nINSERT -100\nEXTRACT_MIN\nEXTRACT_MIN\nEXTRACT_MIN\nEXTRACT_MIN','-100\n-100\n0\n100',1
) c ON TRUE WHERE l.level_number=25 AND p.title='Implement a Min Heap'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

-- Interview scenarios for Level 21
INSERT INTO mind_games(level_id,question,game_type,time_limit,reward_seconds)
SELECT l.id,q.question,q.game_type,60,60 FROM levels l JOIN (
 SELECT 'A singly linked list must be reversed iteratively. Which three pointers or variables are essential?' AS question,'Logic' AS game_type
 UNION ALL SELECT 'A singly linked list has n nodes. What is the time complexity of iterative reversal?' AS question,'Logic'
 UNION ALL SELECT 'Iterative linked-list reversal changes links in place. What extra space does it use?' AS question,'Logic'
) q WHERE l.level_number=21
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options(game_id,option_text,is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
 SELECT 'A singly linked list must be reversed iteratively. Which three pointers or variables are essential?' AS question,'previous, current, and following' AS option_text,1 AS is_correct
 UNION ALL SELECT 'A singly linked list must be reversed iteratively. Which three pointers or variables are essential?','left, right, and middle',0
 UNION ALL SELECT 'A singly linked list must be reversed iteratively. Which three pointers or variables are essential?','head, tail, and hash map',0
 UNION ALL SELECT 'A singly linked list must be reversed iteratively. Which three pointers or variables are essential?','root, parent, and heap',0
 UNION ALL SELECT 'A singly linked list has n nodes. What is the time complexity of iterative reversal?' AS question,'O(n)',1
 UNION ALL SELECT 'A singly linked list has n nodes. What is the time complexity of iterative reversal?','O(log n)',0
 UNION ALL SELECT 'A singly linked list has n nodes. What is the time complexity of iterative reversal?','O(n^2)',0
 UNION ALL SELECT 'A singly linked list has n nodes. What is the time complexity of iterative reversal?','O(1)',0
 UNION ALL SELECT 'Iterative linked-list reversal changes links in place. What extra space does it use?' AS question,'O(1)',1
 UNION ALL SELECT 'Iterative linked-list reversal changes links in place. What extra space does it use?','O(n)',0
 UNION ALL SELECT 'Iterative linked-list reversal changes links in place. What extra space does it use?','O(log n)',0
 UNION ALL SELECT 'Iterative linked-list reversal changes links in place. What extra space does it use?','O(n^2)',0
) o ON o.question=mg.question WHERE l.level_number=21
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);

-- Interview scenarios for Level 22
INSERT INTO mind_games(level_id,question,game_type,time_limit,reward_seconds)
SELECT l.id,q.question,q.game_type,60,60 FROM levels l JOIN (
 SELECT 'An expression validator must remember unmatched opening brackets. Which data structure fits?' AS question,'Logic' AS game_type
 UNION ALL SELECT 'Which sequence of bracket symbols is valid?' AS question,'Logic'
 UNION ALL SELECT 'Valid-parentheses scanning processes n characters and stores at most n openings. What are the complexities?' AS question,'Logic'
) q WHERE l.level_number=22
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options(game_id,option_text,is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
 SELECT 'An expression validator must remember unmatched opening brackets. Which data structure fits?' AS question,'Stack' AS option_text,1 AS is_correct
 UNION ALL SELECT 'An expression validator must remember unmatched opening brackets. Which data structure fits?','Queue',0
 UNION ALL SELECT 'An expression validator must remember unmatched opening brackets. Which data structure fits?','Min heap',0
 UNION ALL SELECT 'An expression validator must remember unmatched opening brackets. Which data structure fits?','Linked list sorted list',0
 UNION ALL SELECT 'Which sequence of bracket symbols is valid?' AS question,'{[()]}',1
 UNION ALL SELECT 'Which sequence of bracket symbols is valid?','([)]',0
 UNION ALL SELECT 'Which sequence of bracket symbols is valid?','{((}',0
 UNION ALL SELECT 'Which sequence of bracket symbols is valid?','][',0
 UNION ALL SELECT 'Valid-parentheses scanning processes n characters and stores at most n openings. What are the complexities?' AS question,'O(n) time and O(n) space',1
 UNION ALL SELECT 'Valid-parentheses scanning processes n characters and stores at most n openings. What are the complexities?','O(1) time and O(n) space',0
 UNION ALL SELECT 'Valid-parentheses scanning processes n characters and stores at most n openings. What are the complexities?','O(n^2) time and O(1) space',0
 UNION ALL SELECT 'Valid-parentheses scanning processes n characters and stores at most n openings. What are the complexities?','O(log n) time and O(1) space',0
) o ON o.question=mg.question WHERE l.level_number=22
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);

-- Interview scenarios for Level 23
INSERT INTO mind_games(level_id,question,game_type,time_limit,reward_seconds)
SELECT l.id,q.question,q.game_type,60,60 FROM levels l JOIN (
 SELECT 'A print-job system processes jobs in arrival order. Which data structure is appropriate?' AS question,'Logic' AS game_type
 UNION ALL SELECT 'Which queue operation removes the oldest element?' AS question,'Logic'
 UNION ALL SELECT 'A deque supports enqueue, dequeue, and size operations. What is the typical time for each?' AS question,'Logic'
) q WHERE l.level_number=23
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options(game_id,option_text,is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
 SELECT 'A print-job system processes jobs in arrival order. Which data structure is appropriate?' AS question,'Queue' AS option_text,1 AS is_correct
 UNION ALL SELECT 'A print-job system processes jobs in arrival order. Which data structure is appropriate?','Stack',0
 UNION ALL SELECT 'A print-job system processes jobs in arrival order. Which data structure is appropriate?','Min heap',0
 UNION ALL SELECT 'A print-job system processes jobs in arrival order. Which data structure is appropriate?','Binary search tree',0
 UNION ALL SELECT 'Which queue operation removes the oldest element?' AS question,'Dequeue',1
 UNION ALL SELECT 'Which queue operation removes the oldest element?','Push',0
 UNION ALL SELECT 'Which queue operation removes the oldest element?','Pop',0
 UNION ALL SELECT 'Which queue operation removes the oldest element?','Heapify',0
 UNION ALL SELECT 'A deque supports enqueue, dequeue, and size operations. What is the typical time for each?' AS question,'O(1)',1
 UNION ALL SELECT 'A deque supports enqueue, dequeue, and size operations. What is the typical time for each?','O(n)',0
 UNION ALL SELECT 'A deque supports enqueue, dequeue, and size operations. What is the typical time for each?','O(log n)',0
 UNION ALL SELECT 'A deque supports enqueue, dequeue, and size operations. What is the typical time for each?','O(n log n)',0
) o ON o.question=mg.question WHERE l.level_number=23
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);

-- Interview scenarios for Level 24
INSERT INTO mind_games(level_id,question,game_type,time_limit,reward_seconds)
SELECT l.id,q.question,q.game_type,60,60 FROM levels l JOIN (
 SELECT 'A pair-finding function needs to check complements in constant expected time. Which structure is ideal?' AS question,'Logic' AS game_type
 UNION ALL SELECT 'In Two Sum, what is stored in the hash dictionary before the complementary index is found?' AS question,'Logic'
 UNION ALL SELECT 'A hash-based Two Sum scans n values once. What are the average time and space complexities?' AS question,'Logic'
) q WHERE l.level_number=24
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options(game_id,option_text,is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
 SELECT 'A pair-finding function needs to check complements in constant expected time. Which structure is ideal?' AS question,'Hash dictionary or set' AS option_text,1 AS is_correct
 UNION ALL SELECT 'A pair-finding function needs to check complements in constant expected time. Which structure is ideal?','Queue',0
 UNION ALL SELECT 'A pair-finding function needs to check complements in constant expected time. Which structure is ideal?','Sorted array only',0
 UNION ALL SELECT 'A pair-finding function needs to check complements in constant expected time. Which structure is ideal?','Bubble sort',0
 UNION ALL SELECT 'In Two Sum, what is stored in the hash dictionary before the complementary index is found?' AS question,'Previously seen value and its index',1
 UNION ALL SELECT 'In Two Sum, what is stored in the hash dictionary before the complementary index is found?','Every sorted pair',0
 UNION ALL SELECT 'In Two Sum, what is stored in the hash dictionary before the complementary index is found?','Only the target',0
 UNION ALL SELECT 'In Two Sum, what is stored in the hash dictionary before the complementary index is found?','Only the array length',0
 UNION ALL SELECT 'A hash-based Two Sum scans n values once. What are the average time and space complexities?' AS question,'O(n) time and O(n) space',1
 UNION ALL SELECT 'A hash-based Two Sum scans n values once. What are the average time and space complexities?','O(n^2) time and O(1) space',0
 UNION ALL SELECT 'A hash-based Two Sum scans n values once. What are the average time and space complexities?','O(log n) time and O(n) space',0
 UNION ALL SELECT 'A hash-based Two Sum scans n values once. What are the average time and space complexities?','O(n log n) time and O(1) space',0
) o ON o.question=mg.question WHERE l.level_number=24
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);

-- Interview scenarios for Level 25
INSERT INTO mind_games(level_id,question,game_type,time_limit,reward_seconds)
SELECT l.id,q.question,q.game_type,60,60 FROM levels l JOIN (
 SELECT 'A scheduler always needs the smallest task. Which heap property and operation are appropriate?' AS question,'Logic' AS game_type
 UNION ALL SELECT 'A new minimum value is inserted into a heap. What heap operation restores the heap property?' AS question,'Logic'
 UNION ALL SELECT 'What are the time complexities of insert and extract-min in a binary min heap?' AS question,'Logic'
) q WHERE l.level_number=25
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options(game_id,option_text,is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
 SELECT 'A scheduler always needs the smallest task. Which heap property and operation are appropriate?' AS question,'Min heap with extract-min' AS option_text,1 AS is_correct
 UNION ALL SELECT 'A scheduler always needs the smallest task. Which heap property and operation are appropriate?','Max heap with extract-max',0
 UNION ALL SELECT 'A scheduler always needs the smallest task. Which heap property and operation are appropriate?','Unsorted array linear scan',0
 UNION ALL SELECT 'A scheduler always needs the smallest task. Which heap property and operation are appropriate?','Queue only',0
 UNION ALL SELECT 'A new minimum value is inserted into a heap. What heap operation restores the heap property?' AS question,'Move the inserted value upward',1
 UNION ALL SELECT 'A new minimum value is inserted into a heap. What heap operation restores the heap property?','Move the root downward only',0
 UNION ALL SELECT 'A new minimum value is inserted into a heap. What heap operation restores the heap property?','Clear all values',0
 UNION ALL SELECT 'A new minimum value is inserted into a heap. What heap operation restores the heap property?','Sort backward',0
 UNION ALL SELECT 'What are the time complexities of insert and extract-min in a binary min heap?' AS question,'O(log n) for both',1
 UNION ALL SELECT 'What are the time complexities of insert and extract-min in a binary min heap?','O(1) for both',0
 UNION ALL SELECT 'What are the time complexities of insert and extract-min in a binary min heap?','O(n) for both',0
 UNION ALL SELECT 'What are the time complexities of insert and extract-min in a binary min heap?','O(n^2) for both',0
) o ON o.question=mg.question WHERE l.level_number=25
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);


-- Phase 11.5: Learning content for Levels 26-30

-- Lessons
INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Binary Tree Traversals',
       'A binary tree has a root and at most a left and right child per node. Tree input in this level uses level-order values: n is listed first, followed by n integers, and -1 represents a missing child. Parent positions in the array are processed from left to right, with 2*i+1 as the left child and 2*i+2 as the right child. Preorder visits root, left, then right. Inorder visits left, root, then right. Postorder visits left, right, then root. Example for [1,2,3,-1,-1,4,5]: preorder 1 2 3 4 5, inorder 2 1 4 3 5, postorder 2 4 5 3 1. Recursive traversal visits every node once. Time complexity is O(n); recursion stack and output storage use O(h) and O(n) respectively, where h is tree height.',
       'class Node:\n    def __init__(self, value):\n        self.value = value\n        self.left = None\n        self.right = None\n\ndef inorder(root):\n    if root is None:\n        return []\n    return inorder(root.left) + [root.value] + inorder(root.right)\n\nprint(inorder(Node(1)))'
FROM levels l
WHERE l.level_number=26
AND NOT EXISTS (SELECT 1 FROM lessons existing WHERE existing.level_id=l.id AND existing.title='Binary Tree Traversals');

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Search in a Binary Search Tree',
       'A binary search tree (BST) keeps every left-subtree value smaller than a node and every right-subtree value greater than that node. Duplicate values are not inserted. Tree input in this level is a sequence of n values to insert one at a time; the target appears on the final line. To search, compare the target with the current node: go left for a smaller target, go right for a larger target, and return True when equal. Example: insert 8, 3, 10, 1, 6. Searching for 6 starts at 8, goes left to 3, then right to 6. Iterative search uses O(h) time and O(1) auxiliary space; h is the tree height. Recursive search uses O(h) time and O(h) call-stack space. A balanced BST takes O(log n) time on average, while a skewed BST takes O(n).',
       'class Node:\n    def __init__(self, value):\n        self.value = value\n        self.left = None\n        self.right = None\n\ndef search(root, target):\n    while root:\n        if target == root.value:\n            return True\n        root = root.left if target < root.value else root.right\n    return False'
FROM levels l
WHERE l.level_number=27
AND NOT EXISTS (SELECT 1 FROM lessons existing WHERE existing.level_id=l.id AND existing.title='Search in a Binary Search Tree');

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Breadth-First Search (BFS)',
       'Breadth-First Search explores a graph level by level from a start vertex. Use a queue, mark the start vertex as visited, and process neighbors from front to back. Graph input in this level is: n vertices and m edges on the first line, followed by m undirected edge pairs u v, then the start vertex. Vertices are numbered from 0 to n-1. Neighbor lists are sorted in ascending order so BFS traversal is deterministic. Example for vertices 0--1--3 and 0--2--3, start 0: queue 0, visit 1 and 2, then visit 3. The traversal result is 0 1 2 3. Disconnected vertices are omitted unless reached from the start. Time complexity is O(n+m). Queue and visited storage use O(n) auxiliary space.',
       'from collections import deque\n\ndef bfs(graph, start):\n    visited = [False] * len(graph)\n    order = []\n    queue = deque([start])\n    visited[start] = True\n    while queue:\n        vertex = queue.popleft()\n        order.append(vertex)\n        for neighbor in graph[vertex]:\n            if not visited[neighbor]:\n                visited[neighbor] = True\n                queue.append(neighbor)\n    return order'
FROM levels l
WHERE l.level_number=28
AND NOT EXISTS (SELECT 1 FROM lessons existing WHERE existing.level_id=l.id AND existing.title='Breadth-First Search (BFS)');

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Dynamic Programming and Climbing Stairs',
       'Climbing Stairs asks how many distinct ways there are to reach step n when one step or two steps may be taken. The final step must come from n-1 or n-2, so ways[n] = ways[n-1] + ways[n-2]. Important base cases are ways[0] = 1 and ways[1] = 1. Step-by-step for n=5: ways[0] through ways[5] are 1,1,2,3,5,8, so there are 8 ways. A bottom-up array provides O(n) time and O(n) space, but the recurrence only needs the previous two values. The optimized implementation uses O(n) time and O(1) extra space.',
       'def climb_stairs(n):\n    if n < 2:\n        return 1\n    previous_two, previous = 1, 1\n    for _ in range(2, n + 1):\n        previous_two, previous = previous, previous_two + previous\n    return previous\n\nprint(climb_stairs(5))'
FROM levels l
WHERE l.level_number=29
AND NOT EXISTS (SELECT 1 FROM lessons existing WHERE existing.level_id=l.id AND existing.title='Dynamic Programming and Climbing Stairs');

INSERT INTO lessons (level_id, title, content, example_code)
SELECT l.id, 'Dijkstra''s Shortest Path',
       'Dijkstra''s algorithm finds shortest paths from one source to vertices in a graph whose edge weights are non-negative. Graph input in this level is: n vertices and m directed edges on the first line, followed by m edge records u v w, then the source and target on the final line. Vertices are numbered from 0 to n-1. Use a min heap of (distance, vertex), initialize the source distance to 0 and all others to infinity, and relax every outgoing edge when a smaller distance is found. A vertex is unreachable when no path exists; print -1 in that case. Example: edges 0->1 cost 4, 0->2 cost 1, 2->1 cost 2, source 0, target 1 gives distance 3. With a binary heap, time complexity is O((n+m) log n), and distance and heap storage use O(n) space.',
       'import heapq\n\ndef dijkstra(graph, source, target):\n    distances = [10**18] * len(graph)\n    distances[source] = 0\n    heap = [(0, source)]\n    while heap:\n        distance, vertex = heapq.heappop(heap)\n        if distance != distances[vertex]:\n            continue\n        if vertex == target:\n            return distance\n        for neighbor, weight in graph[vertex]:\n            candidate = distance + weight\n            if candidate < distances[neighbor]:\n                distances[neighbor] = candidate\n                heapq.heappush(heap, (candidate, neighbor))\n    return -1'
FROM levels l
WHERE l.level_number=30
AND NOT EXISTS (SELECT 1 FROM lessons existing WHERE existing.level_id=l.id AND existing.title='Dijkstra''s Shortest Path');

-- Coding problems
INSERT INTO problems (level_id,title,description,input_format,output_format,constraints_text,starter_code,max_points,free_attempts,penalty_points)
SELECT l.id,'Binary Tree Traversals',
       'Build a binary tree from a level-order array. A value -1 represents a missing node. Print preorder, inorder, and postorder traversals, each on a separate line and with values separated by a space. For an empty tree, print each traversal as an empty line.',
       'The first line contains n, where 0 <= n <= 1000. If n > 0, the next line contains n level-order integers; -1 represents a missing node.',
       'Three lines: preorder, inorder, and postorder',
       '0 <= n <= 1000; -1000000000 <= values != -1 <= 1000000000; -1 means a missing node',
       'class Node:\n    def __init__(self, value):\n        self.value = value\n        self.left = None\n        self.right = None\n\ndef solve():\n    pass\n\nsolve()',100,5,10
FROM levels l WHERE l.level_number=26
AND NOT EXISTS (SELECT 1 FROM problems existing WHERE existing.level_id=l.id AND existing.title='Binary Tree Traversals');

INSERT INTO problems (level_id,title,description,input_format,output_format,constraints_text,starter_code,max_points,free_attempts,penalty_points)
SELECT l.id,'Search in a BST',
       'Read n values and insert them in order into a binary search tree. Ignore duplicate insertions. Search for the target and print FOUND or NOT FOUND.',
       'The first line contains n. The second line contains n space-separated integer insert values. The third line contains target.',
       'FOUND or NOT FOUND',
       '0 <= n <= 100000; -1000000000 <= values and target <= 1000000000',
       'class Node:\n    def __init__(self, value):\n        self.value = value\n        self.left = None\n        self.right = None\n\ndef search(root, target):\n    pass\n\ndef solve():\n    pass\n\nsolve()',100,5,10
FROM levels l WHERE l.level_number=27
AND NOT EXISTS (SELECT 1 FROM problems existing WHERE existing.level_id=l.id AND existing.title='Search in a BST');

INSERT INTO problems (level_id,title,description,input_format,output_format,constraints_text,starter_code,max_points,free_attempts,penalty_points)
SELECT l.id,'Breadth-First Search',
       'Read an undirected graph and print the vertices reachable from start in BFS order. Sort each vertex''s neighbors, and visit neighbors in ascending order. Start is visited before its neighbors. Vertices are 0-based.',
       'The first line contains n m. Each of the next m lines contains u v. The final line contains start.',
       'One line with reachable zero-based vertex numbers separated by spaces',
       '1 <= n <= 100000; 0 <= m <= 200000; 0 <= u,v,start < n',
       'from collections import deque\n\ndef bfs(graph, start):\n    pass\n\ndef solve():\n    pass\n\nsolve()',100,5,10
FROM levels l WHERE l.level_number=28
AND NOT EXISTS (SELECT 1 FROM problems existing WHERE existing.level_id=l.id AND existing.title='Breadth-First Search');

INSERT INTO problems (level_id,title,description,input_format,output_format,constraints_text,starter_code,max_points,free_attempts,penalty_points)
SELECT l.id,'Climbing Stairs',
       'Read n and print the number of distinct ways to climb from step 0 to step n using moves of 1 or 2 steps.',
       'One integer n',
       'One integer',
       '0 <= n <= 45',
       'def climb_stairs(n):\n    pass\n\ndef solve():\n    pass\n\nsolve()',100,5,10
FROM levels l WHERE l.level_number=29
AND NOT EXISTS (SELECT 1 FROM problems existing WHERE existing.level_id=l.id AND existing.title='Climbing Stairs');

INSERT INTO problems (level_id,title,description,input_format,output_format,constraints_text,starter_code,max_points,free_attempts,penalty_points)
SELECT l.id,'Dijkstra''s Shortest Path',
       'Read a directed weighted graph with non-negative edge weights and print the shortest distance from source to target. Print -1 if target is unreachable. Vertices are 0-based.',
       'The first line contains n m. Each of the next m lines contains u v w. The final line contains source target.',
       'One integer: shortest distance or -1',
       '1 <= n <= 100000; 0 <= m <= 200000; 0 <= u,v < n; 0 <= w <= 1000000000; 0 <= source,target < n',
       'import heapq\n\ndef dijkstra(graph, source, target):\n    pass\n\ndef solve():\n    pass\n\nsolve()',100,5,10
FROM levels l WHERE l.level_number=30
AND NOT EXISTS (SELECT 1 FROM problems existing WHERE existing.level_id=l.id AND existing.title='Dijkstra''s Shortest Path');

-- Test cases: one visible and four hidden per coding problem
INSERT INTO test_cases(problem_id,input_data,expected_output,is_hidden)
SELECT p.id,c.input_data,c.expected_output,c.is_hidden FROM problems p JOIN levels l ON l.id=p.level_id JOIN (
 SELECT '7\n1 2 3 -1 -1 4 5' AS input_data,'1 2 3 4 5\n2 1 4 3 5\n2 4 5 3 1' AS expected_output,0 AS is_hidden
 UNION ALL SELECT '0','\n\n',1
 UNION ALL SELECT '1\n10','10\n10\n10',1
 UNION ALL SELECT '3\n1 -1 2','1 2\n1 2\n2 1',1
 UNION ALL SELECT '7\n5 3 7 2 4 6 8','5 3 2 4 7 6 8\n2 3 4 5 6 7 8\n2 4 3 6 8 7 5',1
) c ON TRUE WHERE l.level_number=26 AND p.title='Binary Tree Traversals'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

INSERT INTO test_cases(problem_id,input_data,expected_output,is_hidden)
SELECT p.id,c.input_data,c.expected_output,c.is_hidden FROM problems p JOIN levels l ON l.id=p.level_id JOIN (
 SELECT '5\n8 3 10 1 6\n6' AS input_data,'FOUND' AS expected_output,0 AS is_hidden
 UNION ALL SELECT '5\n8 3 10 1 6\n7','NOT FOUND',1
 UNION ALL SELECT '0\n\n42','NOT FOUND',1
 UNION ALL SELECT '1\n-10\n-10','FOUND',1
 UNION ALL SELECT '7\n50 30 70 20 40 60 80\n20','FOUND',1
) c ON TRUE WHERE l.level_number=27 AND p.title='Search in a BST'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

INSERT INTO test_cases(problem_id,input_data,expected_output,is_hidden)
SELECT p.id,c.input_data,c.expected_output,c.is_hidden FROM problems p JOIN levels l ON l.id=p.level_id JOIN (
 SELECT '6 5\n0 1\n0 2\n1 3\n2 3\n3 4\n0' AS input_data,'0 1 2 3 4' AS expected_output,0 AS is_hidden
 UNION ALL SELECT '4 0\n\n1','1',1
 UNION ALL SELECT '5 4\n0 2\n2 4\n1 3\n3 1\n0','0 2 4',1
 UNION ALL SELECT '5 4\n0 1\n1 2\n2 3\n3 4\n4','4 3 2 1 0',1
 UNION ALL SELECT '6 6\n0 1\n0 3\n1 2\n2 5\n3 4\n4 5\n0','0 1 3 2 4 5',1
) c ON TRUE WHERE l.level_number=28 AND p.title='Breadth-First Search'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

INSERT INTO test_cases(problem_id,input_data,expected_output,is_hidden)
SELECT p.id,c.input_data,c.expected_output,c.is_hidden FROM problems p JOIN levels l ON l.id=p.level_id JOIN (
 SELECT '5','8',0 AS is_hidden
 UNION ALL SELECT '0','1',1
 UNION ALL SELECT '1','1',1
 UNION ALL SELECT '2','2',1
 UNION ALL SELECT '45','1134903170',1
) c ON TRUE WHERE l.level_number=29 AND p.title='Climbing Stairs'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

INSERT INTO test_cases(problem_id,input_data,expected_output,is_hidden)
SELECT p.id,c.input_data,c.expected_output,c.is_hidden FROM problems p JOIN levels l ON l.id=p.level_id JOIN (
 SELECT '3 3\n0 1 4\n0 2 1\n2 1 2\n0 1' AS input_data,'3' AS expected_output,0 AS is_hidden
 UNION ALL SELECT '4 2\n0 1 5\n2 3 7\n0 3','-1',1
 UNION ALL SELECT '1 0\n\n0 0','0',1
 UNION ALL SELECT '5 5\n0 1 10\n0 2 3\n2 1 1\n1 3 2\n2 4 6\n0 3','5',1
 UNION ALL SELECT '4 4\n0 1 0\n1 2 0\n2 3 0\n0 3 100\n0 3','0',1
) c ON TRUE WHERE l.level_number=30 AND p.title='Dijkstra''s Shortest Path'
AND NOT EXISTS (SELECT 1 FROM test_cases tc WHERE tc.problem_id=p.id AND tc.input_data=c.input_data AND tc.expected_output=c.expected_output);

-- Interview scenarios for Level 26
INSERT INTO mind_games(level_id,question,game_type,time_limit,reward_seconds)
SELECT l.id,q.question,q.game_type,60,60 FROM levels l JOIN (
 SELECT 'A binary tree has left and right children. Which visit order produces root, left, right?' AS question,'Logic' AS game_type
 UNION ALL SELECT 'In a binary search tree, which traversal returns values in ascending order?' AS question,'Logic'
 UNION ALL SELECT 'A binary tree has n nodes and height h. What is the typical traversal time and recursion-space complexity?' AS question,'Logic'
) q WHERE l.level_number=26
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options(game_id,option_text,is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
 SELECT 'A binary tree has left and right children. Which visit order produces root, left, right?' AS question,'Preorder' AS option_text,1 AS is_correct
 UNION ALL SELECT 'A binary tree has left and right children. Which visit order produces root, left, right?','Inorder',0
 UNION ALL SELECT 'A binary tree has left and right children. Which visit order produces root, left, right?','Postorder',0
 UNION ALL SELECT 'A binary tree has left and right children. Which visit order produces root, left, right?','Level-only sorting',0
 UNION ALL SELECT 'In a binary search tree, which traversal returns values in ascending order?' AS question,'Inorder' AS option_text,1 AS is_correct
 UNION ALL SELECT 'In a binary search tree, which traversal returns values in ascending order?','Preorder',0
 UNION ALL SELECT 'In a binary search tree, which traversal returns values in ascending order?','Postorder',0
 UNION ALL SELECT 'In a binary search tree, which traversal returns values in ascending order?','Reverse preorder',0
 UNION ALL SELECT 'A binary tree has n nodes and height h. What is the typical traversal time and recursion-space complexity?' AS question,'O(n) time and O(h) recursion space',1
 UNION ALL SELECT 'A binary tree has n nodes and height h. What is the typical traversal time and recursion-space complexity?','O(log n) time and O(n) recursion space',0
 UNION ALL SELECT 'A binary tree has n nodes and height h. What is the typical traversal time and recursion-space complexity?','O(n^2) time and O(1) recursion space',0
 UNION ALL SELECT 'A binary tree has n nodes and height h. What is the typical traversal time and recursion-space complexity?','O(n log n) time and O(n^2) recursion space',0
) o ON o.question=mg.question WHERE l.level_number=26
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);

-- Interview scenarios for Level 27
INSERT INTO mind_games(level_id,question,game_type,time_limit,reward_seconds)
SELECT l.id,q.question,q.game_type,60,60 FROM levels l JOIN (
 SELECT 'A BST lookup reaches a node with value 10 while searching for 6. Which child is checked next?' AS question,'Logic' AS game_type
 UNION ALL SELECT 'A value is missing in a balanced BST with n nodes. What is the average search complexity?' AS question,'Logic'
 UNION ALL SELECT 'Why can a BST built in strictly increasing insertion order become slow to search?' AS question,'Logic'
) q WHERE l.level_number=27
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options(game_id,option_text,is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
 SELECT 'A BST lookup reaches a node with value 10 while searching for 6. Which child is checked next?' AS question,'Left child' AS option_text,1 AS is_correct
 UNION ALL SELECT 'A BST lookup reaches a node with value 10 while searching for 6. Which child is checked next?','Right child',0
 UNION ALL SELECT 'A BST lookup reaches a node with value 10 while searching for 6. Which child is checked next?','Both children',0
 UNION ALL SELECT 'A BST lookup reaches a node with value 10 while searching for 6. Which child is checked next?','Parent only',0
 UNION ALL SELECT 'A value is missing in a balanced BST with n nodes. What is the average search complexity?' AS question,'O(log n)',1
 UNION ALL SELECT 'A value is missing in a balanced BST with n nodes. What is the average search complexity?','O(1)',0
 UNION ALL SELECT 'A value is missing in a balanced BST with n nodes. What is the average search complexity?','O(n)',0
 UNION ALL SELECT 'A value is missing in a balanced BST with n nodes. What is the average search complexity?','O(n^2)',0
 UNION ALL SELECT 'Why can a BST built in strictly increasing insertion order become slow to search?' AS question,'It becomes a skewed chain with height n',1
 UNION ALL SELECT 'Why can a BST built in strictly increasing insertion order become slow to search?','It becomes a complete binary heap',0
 UNION ALL SELECT 'Why can a BST built in strictly increasing insertion order become slow to search?','Duplicate values are always removed',0
 UNION ALL SELECT 'Why can a BST built in strictly increasing insertion order become slow to search?','All values move to the left and root is deleted',0
) o ON o.question=mg.question WHERE l.level_number=27
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);

-- Interview scenarios for Level 28
INSERT INTO mind_games(level_id,question,game_type,time_limit,reward_seconds)
SELECT l.id,q.question,q.game_type,60,60 FROM levels l JOIN (
 SELECT 'A social network feature needs users at minimum distance from a starting user. Which traversal fits?' AS question,'Logic' AS game_type
 UNION ALL SELECT 'BFS neighbor lists are sorted ascending. What does this guarantee?' AS question,'Logic'
 UNION ALL SELECT 'BFS processes n vertices and m undirected edges. What are its time and space complexities?' AS question,'Logic'
) q WHERE l.level_number=28
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options(game_id,option_text,is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
 SELECT 'A social network feature needs users at minimum distance from a starting user. Which traversal fits?' AS question,'Breadth-First Search' AS option_text,1 AS is_correct
 UNION ALL SELECT 'A social network feature needs users at minimum distance from a starting user. Which traversal fits?','Depth-First Search only',0
 UNION ALL SELECT 'A social network feature needs users at minimum distance from a starting user. Which traversal fits?','Dijkstra with negative weights',0
 UNION ALL SELECT 'A social network feature needs users at minimum distance from a starting user. Which traversal fits?','Binary search',0
 UNION ALL SELECT 'BFS neighbor lists are sorted ascending. What does this guarantee?' AS question,'Deterministic traversal order among equally distant vertices',1
 UNION ALL SELECT 'BFS neighbor lists are sorted ascending. What does this guarantee?','The graph becomes a tree',0
 UNION ALL SELECT 'BFS neighbor lists are sorted ascending. What does this guarantee?','Every edge weight becomes negative',0
 UNION ALL SELECT 'BFS neighbor lists are sorted ascending. What does this guarantee?','DFS visits neighbors first',0
 UNION ALL SELECT 'BFS processes n vertices and m undirected edges. What are its time and space complexities?' AS question,'O(n+m) time and O(n) space',1
 UNION ALL SELECT 'BFS processes n vertices and m undirected edges. What are its time and space complexities?','O(n*m) time and O(1) space',0
 UNION ALL SELECT 'BFS processes n vertices and m undirected edges. What are its time and space complexities?','O(n log n) time and O(m) space',0
 UNION ALL SELECT 'BFS processes n vertices and m undirected edges. What are its time and space complexities?','O(n^2) time and O(n^2) space',0
) o ON o.question=mg.question WHERE l.level_number=28
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);

-- Interview scenarios for Level 29
INSERT INTO mind_games(level_id,question,game_type,time_limit,reward_seconds)
SELECT l.id,q.question,q.game_type,60,60 FROM levels l JOIN (
 SELECT 'How many ways are there to climb 4 stairs if moves may be 1 or 2 steps?' AS question,'Logic' AS game_type
 UNION ALL SELECT 'Which recurrence defines the number of ways to climb n stairs?' AS question,'Logic'
 UNION ALL SELECT 'An O(1)-space dynamic programming solution keeps which prior values?' AS question,'Logic'
) q WHERE l.level_number=29
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options(game_id,option_text,is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
 SELECT 'How many ways are there to climb 4 stairs if moves may be 1 or 2 steps?' AS question,'5' AS option_text,1 AS is_correct
 UNION ALL SELECT 'How many ways are there to climb 4 stairs if moves may be 1 or 2 steps?','4',0
 UNION ALL SELECT 'How many ways are there to climb 4 stairs if moves may be 1 or 2 steps?','6',0
 UNION ALL SELECT 'How many ways are there to climb 4 stairs if moves may be 1 or 2 steps?','8',0
 UNION ALL SELECT 'Which recurrence defines the number of ways to climb n stairs?' AS question,'ways[n] = ways[n-1] + ways[n-2]',1
 UNION ALL SELECT 'Which recurrence defines the number of ways to climb n stairs?','ways[n] = ways[n-1] * ways[n-2]',0
 UNION ALL SELECT 'Which recurrence defines the number of ways to climb n stairs?','ways[n] = ways[n-1] - ways[n-2]',0
 UNION ALL SELECT 'Which recurrence defines the number of ways to climb n stairs?','ways[n] = ways[n-2] + 1',0
 UNION ALL SELECT 'An O(1)-space dynamic programming solution keeps which prior values?' AS question,'The previous two Fibonacci-like values',1
 UNION ALL SELECT 'An O(1)-space dynamic programming solution keeps which prior values?','Every previous value',0
 UNION ALL SELECT 'An O(1)-space dynamic programming solution keeps which prior values?','Only the first value',0
 UNION ALL SELECT 'An O(1)-space dynamic programming solution keeps which prior values?','Only the current index',0
) o ON o.question=mg.question WHERE l.level_number=29
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);

-- Interview scenarios for Level 30
INSERT INTO mind_games(level_id,question,game_type,time_limit,reward_seconds)
SELECT l.id,q.question,q.game_type,60,60 FROM levels l JOIN (
 SELECT 'A graph has non-negative edge weights. Which single-source shortest-path algorithm is appropriate?' AS question,'Logic' AS game_type
 UNION ALL SELECT 'Dijkstra''s algorithm extracts which vertex from the heap next?' AS question,'Logic'
 UNION ALL SELECT 'A target has no reachable directed path. What output is used in this level?' AS question,'Logic'
) q WHERE l.level_number=30
AND NOT EXISTS (SELECT 1 FROM mind_games mg WHERE mg.level_id=l.id AND mg.question=q.question);

INSERT INTO mind_game_options(game_id,option_text,is_correct)
SELECT mg.id,o.option_text,o.is_correct FROM mind_games mg JOIN levels l ON l.id=mg.level_id JOIN (
 SELECT 'A graph has non-negative edge weights. Which single-source shortest-path algorithm is appropriate?' AS question,'Dijkstra''s algorithm' AS option_text,1 AS is_correct
 UNION ALL SELECT 'A graph has non-negative edge weights. Which single-source shortest-path algorithm is appropriate?','Breadth-First Search with weights ignored',0
 UNION ALL SELECT 'A graph has non-negative edge weights. Which single-source shortest-path algorithm is appropriate?','Binary search',0
 UNION ALL SELECT 'A graph has non-negative edge weights. Which single-source shortest-path algorithm is appropriate?','Insertion sort',0
 UNION ALL SELECT 'Dijkstra''s algorithm extracts which vertex from the heap next?' AS question,'The unsettled vertex with minimum distance',1
 UNION ALL SELECT 'Dijkstra''s algorithm extracts which vertex from the heap next?','The unsettled vertex with maximum distance',0
 UNION ALL SELECT 'Dijkstra''s algorithm extracts which vertex from the heap next?','The most recently inserted vertex',0
 UNION ALL SELECT 'Dijkstra''s algorithm extracts which vertex from the heap next?','The vertex with maximum degree',0
 UNION ALL SELECT 'A target has no reachable directed path. What output is used in this level?' AS question,'-1',1
 UNION ALL SELECT 'A target has no reachable directed path. What output is used in this level?','0',0
 UNION ALL SELECT 'A target has no reachable directed path. What output is used in this level?','Infinity',0
 UNION ALL SELECT 'A target has no reachable directed path. What output is used in this level?','Not Visited',0
) o ON o.question=mg.question WHERE l.level_number=30
AND NOT EXISTS (SELECT 1 FROM mind_game_options mo WHERE mo.game_id=mg.id AND mo.option_text=o.option_text);\r\n