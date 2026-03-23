const mongoose = require('mongoose');

const WalletTransactionSchema = new mongoose.Schema({
    userId: { type: String, required: true, index: true },
    userModel: { type: String, required: true }, // 'BranchManager' or 'FieldVisitor'
    type: { type: String, enum: ['input', 'output', 'transfer', 'salary'], required: true },
    amount: { type: Number, required: true },
    balanceAfter: { type: Number, required: true },
    reference: { type: String }, // e.g. "Transfer Approved: ID-123"
    date: { type: Date, default: Date.now }
}, {
    timestamps: true,
    collection: 'wallettransactions'
});

module.exports = mongoose.model('WalletTransaction', WalletTransactionSchema);
