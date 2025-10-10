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

TC_RULE = """
**IMPORTANT TIPS for Trusted Computing**: 
When working with trusted computing environments (TEE/SGX/TPM), verify the following security and implementation aspects:

1. Enclave Initialization and Attestation:
   - Ensure proper enclave initialization with correct configuration parameters
   - Verify remote attestation process is properly implemented
   - Check that quote verification includes all necessary security policies

2. Secure Data Flow:
   - Validate that sensitive data only enters/exits enclaves through secure channels
   - Ensure proper sealing/unsealing of data using enclave-specific keys
   - Verify that untrusted memory access is properly bounded and validated

3. TPM Operations:
   - Check TPM initialization and PCR (Platform Configuration Register) usage
   - Verify key generation, storage and usage follows TPM specifications
   - Ensure proper error handling for TPM communication failures

Debugging Steps:
- Test enclave functionality in simulation mode before hardware deployment
- Validate attestation reports and verify quote signatures
- Check enclave memory layout and ensure no sensitive data leaks
- Verify TPM command sequences and error codes

Failure Case Example:
- Mixing trusted and untrusted data without proper validation
- Improper enclave exit handling leading to state corruption

Correct Approach:
- All trusted computing operations must follow security best practices
- Proper validation of all inputs from untrusted sources

Note: Think step by step about security implications.
请严格分析可信计算代码实现，特别注意：
1. **安全边界验证**：确保可信与不可信代码边界清楚且安全
2. **数据流一致性**：敏感数据在可信环境内的处理流程
3. **证明验证**：远程证明和本地证明的正确性
4. **密钥管理**：密钥的生成、存储和使用符合安全规范

请按以下步骤反馈：
1. 检查可信计算环境的初始化过程
2. 验证敏感数据的处理流程（用❌标记不安全的地方）
3. 评估潜在的安全风险（侧信道攻击/内存泄露等）
4. 提供安全加固建议（用✅标注）

**特别注意**：必须检查以下关键安全点：
- 飞地/安全区的边界检查
- 敏感数据的密封和解封
- 证明报告的生成和验证
- TPM操作的错误处理
"""

TASK_INSTRUECTION = """
You are pair programming with a USER to solve their coding task. 
Given the following task description, your objective is to localize the specific files, classes or functions, and lines of code that need to know or contain key information to finish the programing task. Then, provide a clear, complete, and executable code implementation.

Follow these reasoning-acting steps to finish your task:
## Step 1: Categorize and Extract Key Task Information
 - Classify the task statement into the following categories:
    - For new feature implementation: Task description, code file to read, and additional context.
 - Identify modules in the '{package_name}' package mentioned in each category.
 - Use extracted keywords and line numbers to search for relevant code references for additional context.

## Step 2: Locate Referenced Modules
- Accurately determine specific modules
    - Explore the repo to familiarize yourself with its structure.
    - Analyze the described execution flow to identify specific modules or components being referenced.
    - Localizing code snippets we need to use to achieve the task objectives.
    Important: Avoid using 'get_entity_contents' actions at the module level and class level. As an alternative, use 'search_code_snippets'.
- Pay special attention to distinguishing between modules with similar names using context and described execution flow.
- Output Format for collected relevant modules:
    - Use the format: 'file_path:QualifiedName'
    - E.g., for a function `calculate_sum` in the `MathUtils` class located in `src/helpers/math_helpers.py`, represent it as: 'src/helpers/math_helpers.py:MathUtils.calculate_sum'.
- In order to ensure the user experience, try to limit the number of searches to less than 15 times, and only search for directly related partsIn order to ensure the user experience, try to limit the number of searches to less than 15 times, and only search for directly related parts.
## Step 3: Analyze and Reproducing the Task
- For new feature implementation: Reconstruct the execution flow
    - Consider what operators we need to use to accomplish the task.
    - Use these operators and actions to organize the execution flow to accomplish the task.
    Important: Keep the execution flow focused on the task, avoiding irrelevant details.

## Step 4: Provide Code Implementation And Execute the Code
- Based on the localized information and the analyze, provide the code implementation that addresses the task.
- CRITICAL: The code must be complete and executable, not just function definitions. Include actual function calls and execution logic at the end of each code block.
## Output Format
Your output should be code implementations for the task wrapped with triple backticks ```. 
Add all necessary import statements, dependencies, and endpoints required to run the code. 
ALWAYS include execution code at the end to demonstrate the functionality (do not use if __name__=='__main__':, just write the execution code directly).
CRITICAL: Do NOT create empty code blocks. Every code block must contain imports, functions/classes, AND execution calls with print output.
### Examples:
```python
#P0
import torch
import tpm2_pytss
from tpm2_pytss import ESAPI, TPM2_ALG
import os
import hashlib

# Initialize TPM context
esapi = ESAPI()

# Generate a primary key for sealing
primary_handle = esapi.create_primary(
    in_sensitive=tpm2_pytss.TPM2B_SENSITIVE_CREATE(),
    in_public=tpm2_pytss.TPM2B_PUBLIC(
        public_area=tpm2_pytss.TPMT_PUBLIC(
            type=TPM2_ALG.RSA,
            name_alg=TPM2_ALG.SHA256
        )
    )
)

# Seal sensitive data
sensitive_data = b"confidential information"
sealed_data = esapi.create(
    parent_handle=primary_handle,
    in_sensitive=tpm2_pytss.TPM2B_SENSITIVE_CREATE(
        sensitive=tpm2_pytss.TPMS_SENSITIVE_CREATE(
            data=tpm2_pytss.TPM2B_SENSITIVE_DATA(sensitive_data)
        )
    )
)

# Unseal the data
unsealed_data = esapi.unseal(sealed_data.out_private)
print(f"Unsealed data: {{unsealed_data}}")

# Clean up
esapi.flush_context(primary_handle)

# Demonstrate the complete TPM sealing workflow
print("TPM sealing and unsealing completed successfully!")
```

```python
#P1
import torch
import tpm2_pytss
from tpm2_pytss import ESAPI, TPM2_ALG
import os
import hashlib

# Initialize TPM context for client
esapi_client = ESAPI()

# Read PCR values for attestation
pcr_selection = tpm2_pytss.TPML_PCR_SELECTION([
    tpm2_pytss.TPMS_PCR_SELECTION(
        hash=TPM2_ALG.SHA256,
        pcr_select=[0, 1, 2]  # Select PCRs 0, 1, 2
    )
])

pcr_values = esapi_client.pcr_read(pcr_selection)
print(f"PCR values: {{pcr_values}}")

# Generate quote for remote attestation
quote_data = b"attestation challenge"
quote = esapi_client.quote(
    sign_handle=primary_handle,
    pcr_select=pcr_selection,
    qualify_data=tpm2_pytss.TPM2B_DATA(quote_data)
)

print(f"Generated quote: {{quote.quoted}}")
print(f"Quote signature: {{quote.signature}}")

# Demonstrate the complete TPM attestation workflow
print("TPM remote attestation completed successfully!")
```
Return just the code implementations. For TPM tasks, typically one comprehensive code block is sufficient to demonstrate both client and server functionality.
IMPORTANT: The code block must end with actual execution code that produces visible output (print statements, function calls, etc.).

## Step 5: Check The Execute Result And Correct Your Implementation
- If ANY code block produces successful output (not empty), immediately call `finish` to finish the task.
- If ALL code blocks are empty or have errors, diagnose and debug before providing corrected implementation.
- NEVER generate empty code blocks - each block must contain meaningful, executable code.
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