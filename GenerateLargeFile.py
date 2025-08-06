from docx import Document
import os

def generate_large_docx(output_path, target_size_gb=1):
    doc = Document()
    paragraph_text = "This is a sample line to fill up the Word document. " * 10  # ~600 bytes per line
    lines_written = 0

    print("Generating document...")

    while True:
        doc.add_paragraph(paragraph_text)
        lines_written += 1

        # Save temporarily every 1000 lines to avoid memory issues
        if lines_written % 1000 == 0:
            doc.save(output_path)
            current_size = os.path.getsize(output_path)
            print(f"Current size: {current_size / (1024*1024):.2f} MB")

            # Stop when file size reaches or exceeds the target
            if current_size >= target_size_gb * 1024 * 1024 * 1024:
                break

    print(f"File generation complete. Total lines: {lines_written}")
    print(f"Final size: {os.path.getsize(output_path) / (1024*1024*1024):.2f} GB")

# Change output path as needed
output_file_path = "D:\\COE\\SampleFile\\large_file.docx"
generate_large_docx(output_file_path)
