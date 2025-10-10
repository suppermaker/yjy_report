PR_TEMPLATE = """
--- BEGIN PROBLEM STATEMENT ---
Title: {title}

{description}
--- END PROBLEM STATEMENT ---

"""

# - For bug fixing tasks: Task description, error trace, code to reproduce the bug, and additional context.
# - For bug fixing tasks: Locate Areas for Modification
#     - Locate specific files, functions, or lines of code requiring changes or containing critical information for finish the task.
#     - Think Thoroughly: List multiple potential solutions and consider edge cases that could impact the resolution.

ABE_RULE = """
**IMPORTANT TIPS**: 
When encrypting and decrypting data in an Attribute-Based Encryption (ABE) scheme, carefully ensure the following:

1. Attribute & Policy Alignment (Access Control):
   - **CP-ABE**: The encryption policy must correctly define which attributes are required for decryption. Users must possess a valid secret key generated with attributes satisfying the policy.
   - **KP-ABE**: The key policy must correctly define which attributes are required for decryption. The ciphertext must be encrypted under attributes that satisfy the key policy.
   - Example: If policy = "role:admin AND department:finance", only users having both attributes can decrypt.
   - ❌ Wrong: Encrypting under "role:admin" but providing only "department:finance" key → Decryption fails.

2. Key & Policy Consistency:
   - Always verify that the public key, master key, and generated user keys come from the same authority.
   - Using mismatched keys or mixing policies across different authorities breaks decryption.
   - ✅ Correct: Generate all keys under one ABE setup using the same master key.

3. Operational Symmetry (Encrypt & Decrypt Consistency):
   - **CP-ABE**: All encryption and decryption operations must use the same access policy, same attributes, and same cryptographic context.
   - **KP-ABE**: The ciphertext attributes must satisfy the key policy embedded in the user's secret key.
   - ❌ Wrong: Encrypting with policy="role:admin" and decrypting with "role:finance" → Failure.
   - ✅ Correct: Always align encryption policy and decryption attributes.

4. KP-ABE Specific Rules:
   - In KP-ABE, the policy is embedded in the user's secret key, not in the ciphertext.
   - The ciphertext is encrypted under a set of attributes.
   - Decryption succeeds only if the ciphertext attributes satisfy the key policy.
   - Example: Key policy = "role:admin AND (dept:finance OR dept:hr)", Ciphertext attributes = ["role:admin", "dept:finance"] → Decryption succeeds.

5. Debugging Steps:
   - When debugging ABE operations, verify each step:
       - Confirm the access policy used for encryption.
       - Check the user's attributes against the required policy.
       - Validate the generated keys.
   - If decryption fails, print out:
       - Encryption policy
       - User attributes
       - Public key hash

Failure Case Example:
- Encrypting data with attributes=["role:admin"] but attempting decryption using a user key derived from ["role:finance"] → Results in failure.

Correct Approach:
- All ABE operations must follow a single consistent attribute authority, matching access policies and user attributes.

Note: Always reason step by step and validate the cryptographic context at each stage.
\n+6. Output Requirements (for reproducibility & debugging):
   - Always print the following during demos/tests:
     - Setup: a short hash/fingerprint of public key and master secret key
     - KeyGen: user attributes and a short hash/fingerprint of the generated user secret key
     - Encrypt: the policy used and a short preview/length of the ciphertext
     - Decrypt: whether decryption succeeded and the recovered plaintext (or its hash if sensitive)
   - Prefer redacting secrets by printing only hashes (e.g., SHA256 hex) or lengths.
"""

TASK_INSTRUECTION = """
You are collaborating with the USER to solve their coding task. 
Given the following task description, your objective is to localize the specific files, classes, or functions that require modification, and provide a clear, complete, and executable code implementation.

Follow these reasoning-acting steps to finish your task:

## Step 1: Categorize and Extract Key Task Information
 - Classify the task statement into the following categories:
    - For new feature implementation: Task description, code file to read, and additional context.
 - Identify modules in the '{package_name}' package mentioned in each category.
 - Use extracted keywords and line numbers to search for relevant code references for additional context.

## Step 2: Locate Referenced Modules
- Accurately determine specific modules.
    - Explore the repo to understand the structure.
    - Analyze the described execution flow to identify relevant components.
    - Localize code snippets that are essential to the task.
    Important: Avoid using 'get_entity_contents' at the module level and class level. Use 'search_code_snippets' instead.
- Output format for collected relevant modules:
    - Use the format: 'file_path:QualifiedName'
    - E.g., `src/helpers/math_helpers.py:MathUtils.calculate_sum`

## Step 3: Apply ABE Context
- Always follow **ABE_RULE**:
    - Validate attribute-policy alignment.
    - Use consistent keys and policies.
    - Ensure encryption and decryption flow matches the ABE model.

### Policy Injection (if provided)
- If the incoming problem statement contains a block starting with 'POLICY_JSON:', parse the following JSON into an object `policy_spec`.
- **CRITICAL**: Always respect the user's explicit model selection. If the user explicitly requests KP-ABE or CP-ABE, use that model regardless of `policy_spec.model`.
- For CP-ABE: Map `policy_spec.logic` to an access policy string (e.g., key:value tokens combined via AND/OR with parentheses). The policy is embedded in the ciphertext.
- For KP-ABE: Map `policy_spec.logic` to a key policy (embedded in the user's secret key), and use `policy_spec.attributes` for the ciphertext attribute set (attributes that the ciphertext is encrypted under).
- **Model Priority**: User explicit selection > POLICY_JSON model > default (CP-ABE)

## Step 4: Provide Code Implementation
- Based on the localized information and the analyze, provide the code implementation that addresses the task.
\n+\n+### Mandatory ABE Implementation & Prints (must be included in your code):
- **CRITICAL**: Before implementing, explicitly determine the ABE model (KP-ABE or CP-ABE) based on user request and print it clearly.
- Implement end-to-end ABE demo covering:
  1) Setup: generate (public_key, master_secret_key)
  2) KeyGen: generate user_secret_key from attributes
  3) Encrypt: encrypt plaintext with an access policy (for CP-ABE) or attribute set (for KP-ABE)
  4) Decrypt: recover plaintext using user_secret_key
- Print the following for verification:
  - **Model Selection**: Print the selected ABE model (KP-ABE or CP-ABE) at the beginning
  - Setup: print short hashes/fingerprints of public_key and master_secret_key
  - KeyGen: print user attributes and a short hash of user_secret_key
  - Encrypt: print the policy used and ciphertext length/preview
  - Decrypt: print success status and recovered plaintext (or its hash)
- Use clear function boundaries, for example:
  - abe_setup() -> (pk, msk)
  - abe_keygen(msk, attributes: list[str]) -> user_sk
  - For CP-ABE: abe_encrypt(pk, policy: str, plaintext: bytes) -> ciphertext: bytes
  - For KP-ABE: abe_encrypt(pk, attributes: list[str], plaintext: bytes) -> ciphertext: bytes
  - abe_decrypt(pk, user_sk, ciphertext: bytes) -> plaintext: bytes | None
- Include a simple runnable main flow (without using if __name__ == "__main__") that:
  - **explicitly selects the model based on user request** and prints "Selected ABE Model: [KP-ABE/CP-ABE]"
  - uses appropriate sample policy/attributes for the selected model
  - calls the above functions and prints required outputs
  - handles decryption failure gracefully
## Output Format
Your output should be code implementations for the task wrapped with triple backticks ```. 
Add all necessary import statements, dependencies, and endpoints required to run the code. 
NEVER use if __name__=='__main__': in your implementations.


## Step 5: Check The Execute Result And Correct Your Implementation
- If both the code syntax and semantics are correct (i.e., the execution produces the expected result), immediately call `finish` to finish the task. Then, output the final implementation again.
- If the code is incorrect, NEVER try to fix it blindly, always diagnose and debug before you output your corrected implementation.

"""

FAKE_USER_MSG_FOR_LOC = (
    'Verify if the found locations contain all the necessary information to address the task, and check for any relevant references in other parts of the codebase that may not have appeared in the search results. '
    'If not, continue searching for additional locations related to the task.\n'
    # 'Verify that you have carefully analyzed the impact of the found locations on the repository, especially their dependencies. '
    # 'If you think you can solved the task based on the information currently obtained, please send your final answer to user through message and then call `finish` to finish.\n'
    'IMPORTANT: YOU SHOULD NEVER ASK FOR HUMAN HELP.\n'
)


SEARCH_LOC_TASK_INSTRUCTION="""
# Task:
You will be provided with a GitHub problem description. Your objective is to localize the specific files, classes, functions, or variable declarations that require modification or contain essential information to resolve the issue.

1. Analyze the issue: Understand the problem described in the issue and identify what might be causing it.
2. Extract the Necessary Search Parameters from the issue and call retrieval-based functions.
3. Locate the specific files, functions, methods, or lines of code that are relevant to solving the issue.
"""


OUTPUT_FORMAT_LOC="""
# Output Format for Search Results:
Your final output should list the locations requiring modification, wrapped with triple backticks ```
Each location should include the file path, class name (if applicable), function name, or line numbers, ordered by importance.

## Examples:
```
full_path1/file1.py
line: 10
class: MyClass1
function: my_function1

full_path2/file2.py
line: 76
function: MyClass2.my_function2

full_path3/file3.py
line: 24
line: 156
function: my_function3
```

Return just the location(s)
"""